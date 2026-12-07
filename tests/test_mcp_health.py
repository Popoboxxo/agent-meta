"""MCP health WARN checks (#1080 / D17).

``check_mcp_health`` reports, once per affected server and never as an error:

* ``mcp.secret-empty`` — a required secret is set neither non-empty in
  ``secrets.local.yaml`` nor in the environment,
* ``mcp.command-unresolved`` — a stdio server's command (after the python3
  interpreter fallback) does not resolve on ``PATH``.

Honcho is not an error: a missing optional memory server only warns.

Run: python3 -m pytest tests/test_mcp_health.py -v
"""
import socket
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
import scripts.lib.mcp_health as mh
from scripts.lib.log import SyncLog

REG = {
    "reqo": {
        "connection": {"type": "sse", "url": "{{MCP_REQ_URL}}"},
        "secrets": ["MCP_REQ_URL", "MCP_REQ_KEY"],
    },
    "honcho": {
        "connection": {"type": "sse", "url": "{{MCP_HONCHO_URL}}"},
        "secrets": ["MCP_HONCHO_URL"],
    },
    "viz": {"connection": {"type": "stdio", "command": "python3"}, "secrets": []},
}


def _patch(monkeypatch, active, which="/bin/x"):
    monkeypatch.setattr(mh, "load_mcp_registry", lambda *a, **k: REG)
    monkeypatch.setattr(mh, "resolve_active_mcp_servers", lambda *a, **k: active)
    monkeypatch.setattr(mh.shutil, "which", lambda c: which)


def _secrets(tmp_path, text):
    p = tmp_path / ".meta-config" / "secrets.local.yaml"
    p.parent.mkdir(parents=True)
    p.write_text(text, encoding="utf-8")


def test_empty_secret_warns_once_per_server(tmp_path, monkeypatch):
    _patch(monkeypatch, ["reqo"])
    _secrets(tmp_path, 'MCP_REQ_URL: ""\nMCP_REQ_KEY: ""\n')
    log = SyncLog()
    mh.check_mcp_health(tmp_path, tmp_path, {}, log, env={})
    assert len(log.warnings) == 1
    assert (
        "mcp.secret-empty" in log.warnings[0]
        and "MCP_REQ_URL" in log.warnings[0]
        and "MCP_REQ_KEY" in log.warnings[0]
    )


def test_env_var_counts_as_set(tmp_path, monkeypatch):
    _patch(monkeypatch, ["reqo"])
    _secrets(tmp_path, 'MCP_REQ_URL: ""\nMCP_REQ_KEY: ""\n')
    log = SyncLog()
    mh.check_mcp_health(
        tmp_path, tmp_path, {}, log, env={"MCP_REQ_URL": "u", "MCP_REQ_KEY": "k"}
    )
    assert log.warnings == []


def test_filled_secret_no_warn(tmp_path, monkeypatch):
    _patch(monkeypatch, ["reqo"])
    _secrets(tmp_path, "MCP_REQ_URL: u\nMCP_REQ_KEY: k\n")
    log = SyncLog()
    mh.check_mcp_health(tmp_path, tmp_path, {}, log, env={})
    assert log.warnings == []


def test_inactive_server_not_checked(tmp_path, monkeypatch):
    _patch(monkeypatch, [])
    log = SyncLog()
    mh.check_mcp_health(tmp_path, tmp_path, {}, log, env={})
    assert log.warnings == []


def test_unresolved_command_warns(tmp_path, monkeypatch):
    _patch(monkeypatch, ["viz"], which=None)
    log = SyncLog()
    mh.check_mcp_health(tmp_path, tmp_path, {}, log, env={})
    assert len(log.warnings) == 1 and "mcp.command-unresolved" in log.warnings[0]


def test_honcho_missing_secret_is_warning_not_error(tmp_path, monkeypatch):
    _patch(monkeypatch, ["honcho"])
    _secrets(tmp_path, 'MCP_HONCHO_URL: ""\n')
    log = SyncLog()
    mh.check_mcp_health(tmp_path, tmp_path, {}, log, env={})
    assert log.errors == []
    assert len(log.warnings) == 1 and "mcp.secret-empty" in log.warnings[0]


def test_malformed_connection_override_does_not_abort_the_check(tmp_path, monkeypatch):
    """A string ``connection`` override has no ``.get`` — the advisory check
    must skip it instead of raising AttributeError out of the sync (#1080)."""
    monkeypatch.setattr(
        mh, "load_mcp_registry", lambda *a, **k: {"broken": {"connection": "sse"}}
    )
    monkeypatch.setattr(mh, "resolve_active_mcp_servers", lambda *a, **k: ["broken"])
    log = SyncLog()
    mh.check_mcp_health(tmp_path, tmp_path, {}, log, env={})
    assert log.errors == []
    assert log.warnings == []


def test_non_dict_registry_entry_does_not_abort_the_check(tmp_path, monkeypatch):
    monkeypatch.setattr(mh, "load_mcp_registry", lambda *a, **k: {"broken": "sse"})
    monkeypatch.setattr(mh, "resolve_active_mcp_servers", lambda *a, **k: ["broken"])
    log = SyncLog()
    mh.check_mcp_health(tmp_path, tmp_path, {}, log, env={})
    assert log.errors == []
    assert log.warnings == []


# ---------------------------------------------------------------------------
# #1262 (C1): validate_mcp_health — structural URL/secret checks, no network
# ---------------------------------------------------------------------------

def _findings(tmp_path, registry, active, env=None, secrets_text=None, formats=()):
    """Findings with an explicit format list (``()`` = no provider resolved).

    ``formats`` stays explicit here so a test exercises exactly one warning
    family; the ``cwd`` drop warning is covered by its own tests below.
    """
    if secrets_text is not None:
        _secrets(tmp_path, secrets_text)
    return mh.validate_mcp_health(
        tmp_path, tmp_path, {}, env={} if env is None else env,
        registry=registry, active=active, formats=list(formats),
    )


def test_validate_invalid_url_is_error_with_server_name(tmp_path):
    registry = {
        "bad": {"connection": {"type": "sse", "url": "ftp://example.test/mcp"}}
    }
    findings = _findings(tmp_path, registry, ["bad"])
    assert len(findings) == 1
    server, severity, message = findings[0]
    assert server == "bad"
    assert severity == mh.SEVERITY_ERROR
    assert "bad" in message and "ftp" in message


def test_validate_url_without_scheme_is_error(tmp_path):
    registry = {"bad": {"connection": {"type": "sse", "url": "example.test/mcp"}}}
    findings = _findings(tmp_path, registry, ["bad"])
    assert [f[1] for f in findings] == [mh.SEVERITY_ERROR]
    assert "bad" in findings[0][2]


def test_validate_plaintext_secret_is_error_and_value_is_redacted(tmp_path):
    marker = "plain-test-marker"
    registry = {
        "api": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp",
                "headers": {"Authorization": f"Bearer {marker}"},
            }
        }
    }
    findings = _findings(tmp_path, registry, ["api"])
    assert len(findings) == 1
    server, severity, message = findings[0]
    assert server == "api"
    assert severity == mh.SEVERITY_ERROR
    assert "Authorization" in message
    assert marker not in message


def test_validate_url_userinfo_is_plaintext_error_without_value(tmp_path):
    registry = {
        "api": {
            "connection": {
                "type": "sse", "url": "https://user:hunter2@api.test/mcp",
            }
        }
    }
    findings = _findings(tmp_path, registry, ["api"])
    assert [f[1] for f in findings] == [mh.SEVERITY_ERROR]
    assert "hunter2" not in findings[0][2]


def test_validate_valid_env_referenced_config_has_no_findings(tmp_path):
    registry = {
        "api": {
            "connection": {
                "type": "sse",
                "url": "${MCP_API_URL}/mcp",
                "headers": {"Authorization": "Bearer ${MCP_API_TOKEN}"},
            }
        }
    }
    findings = _findings(
        tmp_path, registry, ["api"],
        env={"MCP_API_URL": "https://api.test", "MCP_API_TOKEN": "t"},
    )
    assert findings == []


def test_validate_template_placeholders_are_references(tmp_path):
    registry = {
        "api": {
            "connection": {
                "type": "sse",
                "url": "{{MCP_API_URL}}/mcp",
                "headers": {"Authorization": "Bearer {{MCP_API_TOKEN}}"},
            }
        }
    }
    findings = _findings(
        tmp_path, registry, ["api"],
        env={"MCP_API_URL": "wss://api.test", "MCP_API_TOKEN": "t"},
    )
    assert findings == []


def test_validate_unset_env_var_is_warning_not_error(tmp_path):
    registry = {
        "api": {"connection": {"type": "sse", "url": "{{MCP_API_URL}}/mcp"}}
    }
    findings = _findings(tmp_path, registry, ["api"])
    assert len(findings) == 1
    server, severity, message = findings[0]
    assert server == "api"
    assert severity == mh.SEVERITY_WARNING
    assert "MCP_API_URL" in message


def test_validate_string_connection_override_is_skipped(tmp_path):
    findings = _findings(tmp_path, {"broken": {"connection": "sse"}}, ["broken"])
    assert findings == []


def test_validate_opens_no_network_socket(tmp_path, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("network access attempted by validate_mcp_health")

    monkeypatch.setattr(socket, "socket", _boom)
    monkeypatch.setattr(socket, "create_connection", _boom)
    registry = {
        "api": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp",
                "headers": {"Authorization": "Bearer ${MCP_API_TOKEN}"},
            }
        }
    }
    findings = _findings(tmp_path, registry, ["api"], env={"MCP_API_TOKEN": "t"})
    assert findings == []


# ---------------------------------------------------------------------------
# Env-reference forms: every supported syntax must resolve, never be read as a
# literal secret (#1262 review F1).
# ---------------------------------------------------------------------------

ENV_REF_FORMS = (
    "${env:MCP_API_TOKEN}",   # provider-native connector form
    "{env:MCP_API_TOKEN}",    # provider-native form without the leading ``$``
    "$MCP_API_TOKEN",         # plain shell form
    "${MCP_API_TOKEN}",       # shell / committed-config form
    "{{MCP_API_TOKEN}}",      # catalog template form
)


@pytest.mark.parametrize("ref", ENV_REF_FORMS)
def test_validate_env_ref_form_with_value_is_not_plaintext(tmp_path, ref):
    registry = {
        "api": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp",
                "headers": {"Authorization": f"Bearer {ref}"},
            }
        }
    }
    findings = _findings(tmp_path, registry, ["api"], env={"MCP_API_TOKEN": "t"})
    assert findings == []


@pytest.mark.parametrize("ref", ENV_REF_FORMS)
def test_validate_env_ref_form_unset_is_warning_not_error(tmp_path, ref):
    registry = {
        "api": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp",
                "headers": {"Authorization": f"Bearer {ref}"},
            }
        }
    }
    findings = _findings(tmp_path, registry, ["api"], env={})
    assert [f[1] for f in findings] == [mh.SEVERITY_WARNING]
    assert "MCP_API_TOKEN" in findings[0][2]
    assert "plaintext" not in findings[0][2]


@pytest.mark.parametrize("ref", ["${env:MCP_API_URL}", "{env:MCP_API_URL}", "$MCP_API_URL"])
def test_validate_url_env_ref_form_resolves(tmp_path, ref):
    registry = {"api": {"connection": {"type": "sse", "url": f"{ref}/mcp"}}}
    findings = _findings(tmp_path, registry, ["api"], env={"MCP_API_URL": "https://api.test"})
    assert findings == []


# ---------------------------------------------------------------------------
# Key classification: credential *endpoints* and non-secret look-alikes
# (#1262 review F2). Real credentials must stay flagged.
# ---------------------------------------------------------------------------

def test_validate_url_style_keys_are_not_plaintext_secrets(tmp_path):
    """``*_url``/``*_uri`` keys describe an endpoint, not a credential value."""
    registry = {
        "api": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp",
                "headers": {
                    "authorization_url": "https://auth.test/authorize",
                    "token_url": "https://auth.test/token",
                    "token_uri": "https://auth.test/token",
                },
            }
        }
    }
    assert _findings(tmp_path, registry, ["api"]) == []


def test_validate_author_header_is_not_flagged(tmp_path):
    """``X-Author`` names a person, not an ``auth`` credential."""
    registry = {
        "api": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp",
                "headers": {"X-Author": "Jane Doe"},
            }
        }
    }
    assert _findings(tmp_path, registry, ["api"]) == []


@pytest.mark.parametrize(
    "key", ["Authorization", "token", "api_key", "X-Api-Key", "password", "apiKey"]
)
def test_validate_real_credential_keys_stay_plaintext_errors(tmp_path, key):
    """The endpoint/word-boundary exemption must not loosen genuine slots."""
    registry = {
        "api": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp",
                "headers": {key: "literal-secret-value"},
            }
        }
    }
    findings = _findings(tmp_path, registry, ["api"])
    assert [f[1] for f in findings] == [mh.SEVERITY_ERROR]
    assert key in findings[0][2]
    assert "literal-secret-value" not in findings[0][2]


# ---------------------------------------------------------------------------
# #814: unknown connection keys + externally generated host config
# ---------------------------------------------------------------------------


def test_validate_unknown_connection_key_is_warning_naming_server_and_keys(tmp_path):
    """AC-4: a key the builder does not understand must not vanish silently."""
    registry = {
        "atlas": {
            "connection": {
                "type": "stdio",
                "command": "projectatlas",
                "args": [],
                "zeta": 1,
                "alpha": 2,
            }
        }
    }
    findings = _findings(tmp_path, registry, ["atlas"])
    warnings = [f for f in findings if f[1] == mh.SEVERITY_WARNING]
    assert len(warnings) == 1, findings
    server, _severity, message = warnings[0]
    assert server == "atlas"
    assert "alpha" in message and "zeta" in message
    assert "connection" in message
    # never an error — --validate stays advisory here
    assert not [f for f in findings if f[1] == mh.SEVERITY_ERROR]


def test_validate_known_connection_keys_produce_no_key_warning(tmp_path):
    registry = {
        "viz": {
            "connection": {
                "type": "stdio",
                "command": "python3",
                "args": ["scripts/viz-logger.py"],
                "cwd": "/repo",
                "env": {"X": "1"},
            }
        }
    }
    assert _findings(tmp_path, registry, ["viz"]) == []


def test_validate_config_generated_by_is_warning(tmp_path):
    """AC-2(b)/AC-3: an externally generated entry warns that the emitted entry
    may not be runnable without running the generating tool."""
    registry = {
        "projectatlas": {
            "config-generated-by": "projectatlas init",
            "connection": {"type": "stdio", "command": "projectatlas", "args": []},
        }
    }
    findings = _findings(tmp_path, registry, ["projectatlas"])
    warnings = [f for f in findings if f[1] == mh.SEVERITY_WARNING]
    assert len(warnings) == 1, findings
    server, _severity, message = warnings[0]
    assert server == "projectatlas"
    assert "projectatlas init" in message
    assert not [f for f in findings if f[1] == mh.SEVERITY_ERROR]


def test_validate_inactive_config_generated_by_is_not_reported(tmp_path):
    registry = {
        "projectatlas": {
            "config-generated-by": "projectatlas init",
            "connection": {"type": "stdio", "command": "projectatlas", "args": []},
        }
    }
    assert _findings(tmp_path, registry, []) == []


# ---------------------------------------------------------------------------
# #814 review F5: ``cwd`` is format-gated (``cwd-capable`` trait), never silent
# ---------------------------------------------------------------------------


def _cwd_registry():
    return {
        "srv": {
            "connection": {
                "type": "stdio",
                "command": "x",
                "args": [],
                "cwd": "{{MCP_REPO_ROOT}}",
            }
        }
    }


@pytest.mark.parametrize("fmt", ["opencode-json", "opencode-json-v2", "claude-settings",
                                 "kimi-json", "zcode-json"])
def test_cwd_warning_silent_for_a_verified_format(tmp_path, fmt):
    assert _findings(tmp_path, _cwd_registry(), ["srv"], formats=[fmt]) == []


@pytest.mark.parametrize("fmt", ["continue-yaml", "gemini-settings",
                                "antigravity-mcp-json", "vscode-settings",
                                "codex-toml-mcp"])
def test_cwd_dropped_for_unverified_format_is_a_warning_naming_server_and_format(
    tmp_path, fmt
):
    findings = _findings(tmp_path, _cwd_registry(), ["srv"], formats=[fmt])
    assert [f[1] for f in findings] == [mh.SEVERITY_WARNING], findings
    server, _severity, message = findings[0]
    assert server == "srv"
    assert "cwd" in message and fmt in message
    assert "unverified" in message
    # never an error — the sync stays green, the drop is only made visible
    assert not [f for f in findings if f[1] == mh.SEVERITY_ERROR]


def test_cwd_warning_lists_only_the_formats_that_drop_it(tmp_path):
    findings = _findings(
        tmp_path, _cwd_registry(), ["srv"],
        formats=["claude-settings", "continue-yaml", "gemini-settings"],
    )
    assert len(findings) == 1, findings
    message = findings[0][2]
    assert "continue-yaml" in message and "gemini-settings" in message
    assert "claude-settings" not in message


def test_cwd_warning_is_absent_without_a_cwd_value(tmp_path):
    registry = {
        "srv": {"connection": {"type": "stdio", "command": "x", "args": []}}
    }
    assert _findings(tmp_path, registry, ["srv"], formats=["continue-yaml"]) == []


def test_cwd_warning_ignores_a_non_stdio_connection(tmp_path):
    registry = {
        "srv": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp",
                "cwd": "/repo",
            }
        }
    }
    assert _findings(tmp_path, registry, ["srv"], formats=["continue-yaml"]) == []


def test_active_mcp_formats_reads_the_resolved_provider_config(tmp_path):
    """The format list is data (provider registry + selection), not a literal."""
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "ai-providers.yaml").write_text(
        "providers:\n"
        "  Alpha:\n"
        "    agents_dir: .alpha/agents\n"
        "    mcp-config:\n"
        "      committed-file: .alpha/mcp.json\n"
        "      format: continue-yaml\n",
        encoding="utf-8",
    )
    formats = mh._active_mcp_formats(tmp_path, {"ai-providers": ["Alpha"]})
    assert formats == ["continue-yaml"]


def test_active_mcp_formats_is_fail_soft(tmp_path):
    """An unreadable registry must not break --validate."""
    assert mh._active_mcp_formats(tmp_path, {"ai-providers": ["Nope"]}) == []




# ---------------------------------------------------------------------------
# Deprecated alias (SPEC-REQOGNILOOM-ACTIVATION-2026-12-07, IC-9 / Q2)
# ---------------------------------------------------------------------------

def _deprecated_registry():
    return {
        "reqo": {
            "connection": {
                "type": "sse",
                "url": "{{MCP_REQ_URL}}/mcp/sse/",
                "headers": {"X-API-Key": "{{MCP_REQ_KEY}}"},
            },
            "secrets": ["MCP_REQ_URL", "REQ_KEY"],
            "secrets-deprecated": ["MCP_REQ_KEY"],
        }
    }


def test_deprecated_alias_warns_once_and_names_canonical_target(tmp_path, monkeypatch):
    registry = _deprecated_registry()
    monkeypatch.setattr(mh, "load_mcp_registry", lambda *a, **k: registry)
    monkeypatch.setattr(mh, "resolve_active_mcp_servers", lambda *a, **k: ["reqo"])
    _secrets(tmp_path, 'MCP_REQ_URL: "u"\nMCP_REQ_KEY: "reqlo_value"\n')
    log = SyncLog()

    mh.check_mcp_health(tmp_path, tmp_path, {}, log, env={})

    deprecated = [w for w in log.warnings if "mcp.secret-deprecated" in w]
    assert len(deprecated) == 1
    assert "MCP_REQ_KEY" in deprecated[0] and "REQ_KEY" in deprecated[0]
    # the alias covers the canonical secret — no misleading "empty" warning
    assert not [w for w in log.warnings if "mcp.secret-empty" in w]
    # never echo the value
    assert "reqlo_value" not in deprecated[0]


def test_canonical_secret_suppresses_deprecated_warning(tmp_path, monkeypatch):
    registry = _deprecated_registry()
    monkeypatch.setattr(mh, "load_mcp_registry", lambda *a, **k: registry)
    monkeypatch.setattr(mh, "resolve_active_mcp_servers", lambda *a, **k: ["reqo"])
    _secrets(tmp_path, 'MCP_REQ_URL: "u"\nREQ_KEY: "canonical"\nMCP_REQ_KEY: "old"\n')
    log = SyncLog()

    mh.check_mcp_health(tmp_path, tmp_path, {}, log, env={})

    assert not [w for w in log.warnings if "mcp.secret-deprecated" in w]
    assert log.warnings == []


def test_both_names_unset_keeps_secret_empty_warning(tmp_path, monkeypatch):
    registry = _deprecated_registry()
    monkeypatch.setattr(mh, "load_mcp_registry", lambda *a, **k: registry)
    monkeypatch.setattr(mh, "resolve_active_mcp_servers", lambda *a, **k: ["reqo"])
    _secrets(tmp_path, 'MCP_REQ_URL: "u"\n')
    log = SyncLog()

    mh.check_mcp_health(tmp_path, tmp_path, {}, log, env={})

    empty = [w for w in log.warnings if "mcp.secret-empty" in w]
    assert len(empty) == 1 and "REQ_KEY" in empty[0]
    assert not [w for w in log.warnings if "mcp.secret-deprecated" in w]


# ---------------------------------------------------------------------------
# Connection header contract (IC-1 / IC-8, `mcp.connection-header`)
# ---------------------------------------------------------------------------

def _header_findings(tmp_path, headers):
    registry = {
        "srv": {
            "connection": {
                "type": "sse",
                "url": "https://api.test/mcp/sse/",
                "auth-contract": mh.AUTH_CONTRACT_SINGLE_CREDENTIAL,
                "headers": headers,
            }
        }
    }
    return _findings(tmp_path, registry, ["srv"])


def test_two_credential_headers_are_an_error_naming_headers_not_values(tmp_path):
    findings = _header_findings(
        tmp_path,
        {
            "Authorization": "Bearer ${TOKEN}",
            "X-API-Key": "${API_KEY}",
        },
    )
    errors = [f for f in findings if f[1] == mh.SEVERITY_ERROR]
    assert len(errors) == 1
    assert "Authorization" in errors[0][2] and "X-API-Key" in errors[0][2]
    assert "${TOKEN}" not in errors[0][2] and "${API_KEY}" not in errors[0][2]


def test_identity_header_is_an_error(tmp_path):
    findings = _header_findings(
        tmp_path,
        {"X-API-Key": "${API_KEY}", "X-Project-ID": "${PROJECT_ID}"},
    )
    errors = [f for f in findings if f[1] == mh.SEVERITY_ERROR]
    assert len(errors) == 1
    assert "X-Project-ID" in errors[0][2]


def test_single_credential_header_is_clean(tmp_path):
    findings = _findings(
        tmp_path,
        {
            "srv": {
                "connection": {
                    "type": "sse",
                    "url": "https://api.test/mcp/sse/",
                    "headers": {"X-API-Key": "${API_KEY}"},
                }
            }
        },
        ["srv"],
        env={"API_KEY": "set"},
    )
    assert findings == []
