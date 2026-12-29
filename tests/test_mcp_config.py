"""Regression tests for MCP provider config generation (scripts/lib/mcp.py).

Covers audit findings #388/#400: Claude Code does not read a top-level
`mcpServers` key from settings.json/settings.local.json — only from
.mcp.json at the project root. Writing there previously produced a fully
inert, silently-broken MCP integration.
"""

import json
import re
try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib
from pathlib import Path

import yaml
import pytest

from scripts.lib.artifact_validate import validate_json_document
from scripts.lib.log import SyncLog
from scripts.lib.mcp import (
    _generate_rule_content,
    _update_json_config,
    build_mcp_guardrails_list,
    generate_mcp_artifacts,
    generate_provider_configs,
)
from scripts.lib.mcp_provider_config import (
    _build_connection_entry,
    _update_codex_toml_config,
    _update_continue_yaml_config,
    _update_zcode_json_config,
    _write_provider_config,
)
from scripts.lib.providers import load_providers_config


def test_claude_mcp_config_targets_mcp_json_not_settings():
    # Regression test for #388/#400: the real config/ai-providers.yaml must
    # point Claude's mcp-config at .mcp.json, not at settings.json/
    # settings.local.json (which Claude Code never reads mcpServers from).
    repo_root = Path(__file__).resolve().parents[1]
    provider_config = load_providers_config(repo_root)
    mcp_cfg = provider_config["Claude"]["mcp-config"]
    assert mcp_cfg["committed-file"] == ".mcp.json"
    assert mcp_cfg["secrets-file"] == ".mcp.json"
    assert ".mcp.json" in provider_config["Claude"]["gitignore_entries"]


def test_every_provider_secrets_file_is_gitignored():
    # Regression test found live in a follow-up system audit (2026-08-07):
    # Continue's mcp-config.secrets-file was `.continue/config.local.yaml`,
    # but gitignore_entries listed `.continue/settings.local.yaml` -- a
    # filename that matched nothing, so the real secrets file was never
    # gitignored. Opencode had the same class of gap: its secrets-file
    # (`.opencode/mcp.local.json`) is a *third*, distinct path from
    # settings_local_file and was missing from gitignore_entries entirely.
    # Both are the same severity as #388/#400 (secrets ending up somewhere
    # unprotected) -- generalized here so it can't silently regress again
    # for any provider, present or future.
    repo_root = Path(__file__).resolve().parents[1]
    provider_config = load_providers_config(repo_root)
    missing = []
    for name, pc in provider_config.items():
        secrets_file = pc.get("mcp-config", {}).get("secrets-file")
        settings_local = pc.get("settings_local_file")
        entries = set(pc.get("gitignore_entries", []))
        for path in (secrets_file, settings_local):
            if path and path not in entries:
                missing.append(f"{name}: {path!r} not in gitignore_entries")
    assert not missing, "\n".join(missing)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _write_mcp_catalog(agent_meta_root: Path, servers: dict) -> None:
    # mcp_registry.load_mcp_registry now sources from the unified
    # config/plugin-catalog.yaml (kind: mcp-server slice) instead of the old
    # config/mcp-registry.yaml — see scripts/lib/plugins.py.
    plugins = {name: {**sdef, "kind": "mcp-server"} for name, sdef in servers.items()}
    _write(
        agent_meta_root / "config" / "plugin-catalog.yaml",
        yaml.dump({"version": "1.0.0", "plugins": plugins}),
    )


def test_generate_provider_configs_writes_resolved_secrets_to_mcp_json(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"

    _write_mcp_catalog(agent_meta_root, {
        "example-server": {
            "description": "test server",
            "connection": {
                "type": "sse",
                "url": "{{EXAMPLE_URL}}",
                "headers": {"Authorization": "Bearer {{EXAMPLE_TOKEN}}"},
            },
        }
    })
    _write(
        project_root / ".meta-config" / "secrets.local.yaml",
        yaml.dump({"EXAMPLE_URL": "https://real.example.com", "EXAMPLE_TOKEN": "sk-real-secret"}),
    )

    config = {"mcp-servers": ["example-server"], "platforms": []}
    provider_config = {
        "Claude": {
            "mcp-config": {
                "committed-file": ".mcp.json",
                "secrets-file": ".mcp.json",
                "format": "claude-settings",
            }
        }
    }
    log = SyncLog()

    generate_provider_configs(
        agent_meta_root, project_root, config, provider_config, log,
        dry_run=False, provider="Claude",
    )

    mcp_json_path = project_root / ".mcp.json"
    assert mcp_json_path.exists()
    written = json.loads(mcp_json_path.read_text(encoding="utf-8"))
    assert "example-server" in written["mcpServers"]
    entry = written["mcpServers"]["example-server"]
    # Real, resolved secret values — not the {{VAR}}/${VAR} placeholder form.
    assert entry["url"] == "https://real.example.com"
    assert entry["headers"]["Authorization"] == "Bearer sk-real-secret"

    # Must NOT have leaked mcpServers into settings.json/settings.local.json —
    # those files should not even exist, since nothing else in this test
    # writes them and generate_provider_configs() only touches the
    # configured committed-file/secrets-file paths.
    assert not (project_root / ".claude" / "settings.json").exists()
    assert not (project_root / ".claude" / "settings.local.json").exists()


def test_generate_provider_configs_same_file_deployment_writes_final_state_once(tmp_path):
    # Same-file deployment (committed-file == secrets-file == .mcp.json,
    # audit #388/#400): with secrets.local.yaml present, the committed
    # ${VAR}-placeholder pass is an intermediate state the secrets pass
    # overwrites within the same run. Writing it anyway made a lone
    # `sync.py --check` report a permanent false "out of sync": the dry-run
    # evaluates BOTH renders against the final on-disk state — the
    # placeholder render differs (counted as pending WRITE) while the
    # resolved render matches (SKIP) — and can never reach exit 0.
    # Contract: exactly ONE write lands on the shared target (the final,
    # resolved form), and a follow-up dry-run (--check semantics) finds
    # no pending write at all.
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"

    _write_mcp_catalog(agent_meta_root, {
        "example-server": {
            "description": "test server",
            "connection": {
                "type": "sse",
                "url": "{{EXAMPLE_URL}}",
            },
        }
    })
    _write(
        project_root / ".meta-config" / "secrets.local.yaml",
        yaml.dump({"EXAMPLE_URL": "https://real.example.com"}),
    )

    config = {"mcp-servers": ["example-server"], "platforms": []}
    provider_config = {
        "Claude": {
            "mcp-config": {
                "committed-file": ".mcp.json",
                "secrets-file": ".mcp.json",
                "format": "claude-settings",
            }
        }
    }

    log = SyncLog()
    generate_provider_configs(
        agent_meta_root, project_root, config, provider_config, log,
        dry_run=False, provider="Claude",
    )

    writes = [a for a in log.actions if ".mcp.json" in a and "[WRITE" in a]
    assert len(writes) == 1, (
        f"same-file deployment must write the final state exactly once, got: {writes}"
    )
    written = json.loads((project_root / ".mcp.json").read_text(encoding="utf-8"))
    entry = written["mcpServers"]["example-server"]
    assert entry["url"] == "https://real.example.com"  # resolved, not ${VAR}

    # --check semantics: a dry-run against the settled file must be clean.
    check_log = SyncLog()
    generate_provider_configs(
        agent_meta_root, project_root, config, provider_config, check_log,
        dry_run=True, provider="Claude",
    )
    pending = [a for a in check_log.actions if ".mcp.json" in a and "[WRITE" in a]
    assert pending == [], f"--check found unfixable pending writes: {pending}"


def test_update_json_config_self_heals_empty_file(tmp_path):
    # Regression test for #400 Secondary Finding A: a zero-byte existing
    # file must not be treated as an unparseable conflict that silently
    # skips MCP injection.
    path = tmp_path / ".mcp.json"
    path.write_text("", encoding="utf-8")
    log = SyncLog()

    _update_json_config(path, "mcpServers", {"foo": {"type": "sse", "url": "https://x"}}, log, dry_run=False, allow_secrets=True)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["mcpServers"]["foo"]["url"] == "https://x"


def test_generate_provider_configs_warns_about_leftover_mcp_servers_key(tmp_path):
    # Migration aid for #388/#400: a project synced before the .mcp.json fix
    # can have an inert mcpServers block left over in settings.local.json.
    # sync.py must call this out instead of leaving it silently stale.
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"

    _write_mcp_catalog(agent_meta_root, {
        "example-server": {
            "connection": {"type": "sse", "url": "{{EXAMPLE_URL}}"},
        }
    })
    # Simulate the pre-fix leftover in the old target file.
    _write(
        project_root / ".claude" / "settings.local.json",
        json.dumps({"mcpServers": {"example-server": {"type": "sse", "url": "${EXAMPLE_URL}"}}}),
    )

    config = {"mcp-servers": ["example-server"], "platforms": []}
    provider_config = {
        "Claude": {
            "settings_file": ".claude/settings.json",
            "settings_local_file": ".claude/settings.local.json",
            "mcp-config": {
                "committed-file": ".mcp.json",
                "secrets-file": ".mcp.json",
                "format": "claude-settings",
            },
        }
    }
    log = SyncLog()

    generate_provider_configs(
        agent_meta_root, project_root, config, provider_config, log,
        dry_run=False, provider="Claude",
    )

    assert any("leftover 'mcpServers'" in w for w in log.warnings)


# ---------------------------------------------------------------------------
# build_mcp_guardrails_list — generated (not hand-maintained) hard-prohibitions
# ---------------------------------------------------------------------------

def test_build_mcp_guardrails_list_renders_active_servers_with_blocked_tools():
    registry = {
        "honcho": {"tools": {"blocked_tools": ["delete_conclusion", "set_config"]}},
        "playwright": {"tools": {"blocked_tools": ["browser_evaluate"]}},
        "reqflow": {"tools": {"blocked_tools": ["issue.delete"]}},  # not active
    }
    result = build_mcp_guardrails_list(registry, ["honcho", "playwright"])
    lines = result.splitlines()
    assert lines == [
        "- **honcho:** `delete_conclusion`, `set_config` — absolut verboten.",
        "- **playwright:** `browser_evaluate` — absolut verboten.",
    ]


def test_build_mcp_guardrails_list_sorted_regardless_of_input_order():
    registry = {
        "zserver": {"tools": {"blocked_tools": ["z_tool"]}},
        "aserver": {"tools": {"blocked_tools": ["a_tool"]}},
    }
    result = build_mcp_guardrails_list(registry, ["zserver", "aserver"])
    assert result.splitlines()[0].startswith("- **aserver:**")


def test_build_mcp_guardrails_list_excludes_servers_without_blocked_tools():
    registry = {
        "honcho": {"tools": {"blocked_tools": ["delete_conclusion"]}},
        "viz-logger": {"tools": {"allowed_tools": ["log_event"]}},  # no blocked list
    }
    result = build_mcp_guardrails_list(registry, ["honcho", "viz-logger"])
    assert "viz-logger" not in result
    assert "honcho" in result


def test_build_mcp_guardrails_list_empty_when_no_active_server_has_blocked_tools():
    result = build_mcp_guardrails_list({}, [])
    assert result == "- (keine aktiven MCP-Server mit gesperrten Tools)"


# ---------------------------------------------------------------------------
# Codex (codex-toml-mcp), ZCode (zcode-json), KimiCode (claude-settings reuse)
# ---------------------------------------------------------------------------

def _codex_mcp_entries() -> dict:
    """Committed-entry shape as produced by _build_connection_entry(secrets=None):
    {{VAR}} already substituted to ${VAR}, plus the generic `type` discriminator.
    """
    return {
        "filesystem": {
            "type": "stdio",
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-filesystem", "/tmp/ws"],
            "env": {"NODE_ENV": "${NODE_ENV}"},
        },
        "search": {
            "type": "sse",
            "url": "${SEARCH_URL}",
            "headers": {"Authorization": "Bearer ${SEARCH_TOKEN}", "X-Custom": "${CUSTOM_VAL}"},
        },
    }


def test_codex_toml_mcp_writer_golden(tmp_path):
    path = tmp_path / ".codex" / "config.toml"
    log = SyncLog()
    entries = _codex_mcp_entries()

    _update_codex_toml_config(path, entries, log, dry_run=False, allow_secrets=True)

    content = path.read_text(encoding="utf-8")
    # The emitted block must be valid TOML.
    parsed = tomllib.loads(content)
    assert "[mcp_servers.filesystem]" in content
    assert "[mcp_servers.search]" in content

    filesystem = parsed["mcp_servers"]["filesystem"]
    assert filesystem["command"] == "npx"
    assert filesystem["args"] == ["-y", "@modelcontextprotocol/server-filesystem", "/tmp/ws"]
    assert filesystem["env"] == {"NODE_ENV": "${NODE_ENV}"}  # ${VAR} placeholders preserved
    assert "type" not in filesystem  # Codex has no type discriminator

    search = parsed["mcp_servers"]["search"]
    assert search["url"] == "${SEARCH_URL}"
    # Bearer ${VAR} header → native bearer_token_env_var env indirection (V8).
    assert search["bearer_token_env_var"] == "SEARCH_TOKEN"
    # CX-1: the static header map is spelled `http_headers` in Codex, not `headers`.
    assert "headers" not in search
    assert "Authorization" not in search["http_headers"]
    assert search["http_headers"]["X-Custom"] == "${CUSTOM_VAL}"
    assert "type" not in search

    # Idempotent: re-run on unchanged content → skip, file untouched.
    log2 = SyncLog()
    _update_codex_toml_config(path, entries, log2, dry_run=False, allow_secrets=True)
    assert bool(log2.unchanged)
    assert path.read_text(encoding="utf-8") == content


def test_codex_toml_mcp_writer_preserves_user_content_and_replaces_block(tmp_path):
    path = tmp_path / ".codex" / "config.toml"
    _write(path, '# my hand-written profile\n[profile.full]\nmodel = "gpt-5.5"\n')
    log = SyncLog()

    _update_codex_toml_config(path, _codex_mcp_entries(), log, dry_run=False, allow_secrets=True)
    first = path.read_text(encoding="utf-8")
    # Block appended at the end — user content above it is untouched.
    assert first.startswith('# my hand-written profile\n[profile.full]\nmodel = "gpt-5.5"\n\n')

    # A changed server set replaces the managed block in place, keeping the
    # user content byte-identical.
    _update_codex_toml_config(
        path, {"only": {"type": "stdio", "command": "uvx", "args": ["m"]}},
        log, dry_run=False, allow_secrets=True,
    )
    second = path.read_text(encoding="utf-8")
    assert second.startswith('# my hand-written profile\n[profile.full]\nmodel = "gpt-5.5"\n\n')
    assert "[mcp_servers.only]" in second
    assert "filesystem" not in second
    assert "search" not in second
    parsed = tomllib.loads(second)
    assert set(parsed["mcp_servers"]) == {"only"}
    assert parsed["profile"]["full"]["model"] == "gpt-5.5"


def test_generate_provider_configs_codex_toml_wires_committed_file(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"

    _write_mcp_catalog(agent_meta_root, {
        "search": {
            "connection": {
                "type": "sse",
                "url": "{{SEARCH_URL}}",
                "headers": {"Authorization": "Bearer {{SEARCH_TOKEN}}"},
            },
        },
        "local-fs": {
            "connection": {
                "type": "stdio",
                "command": "npx",
                "args": ["-y", "fs"],
                "env": {"API_KEY": "{{API_KEY}}"},
            },
        },
    })

    config = {"mcp-servers": ["search", "local-fs"], "platforms": []}
    provider_config = {
        "Codex": {
            "mcp-config": {
                "committed-file": ".codex/config.toml",
                "format": "codex-toml-mcp",
            }
        }
    }
    log = SyncLog()

    generate_provider_configs(
        agent_meta_root, project_root, config, provider_config, log,
        dry_run=False, provider="Codex",
    )

    toml_path = project_root / ".codex" / "config.toml"
    assert toml_path.exists()
    parsed = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    # {{VAR}} → ${VAR} committed substitution happened before rendering.
    assert parsed["mcp_servers"]["search"]["url"] == "${SEARCH_URL}"
    assert parsed["mcp_servers"]["search"]["bearer_token_env_var"] == "SEARCH_TOKEN"
    assert "Authorization" not in parsed["mcp_servers"]["search"].get("http_headers", {})
    assert parsed["mcp_servers"]["local-fs"]["command"] == "npx"
    assert parsed["mcp_servers"]["local-fs"]["env"] == {"API_KEY": "${API_KEY}"}
    # V8: Codex has no secrets-file — no local file may be generated.
    assert not (project_root / ".codex" / "config.local.toml").exists()


def test_codex_mcp_config_has_no_secrets_file():
    # V8: Codex has no include/import mechanism for a second TOML file — a
    # secrets-file entry would be dead config that is silently never read.
    repo_root = Path(__file__).resolve().parents[1]
    provider_config = load_providers_config(repo_root)
    assert "secrets-file" not in provider_config["Codex"]["mcp-config"]
    assert provider_config["Codex"]["mcp-config"]["format"] == "codex-toml-mcp"
    assert provider_config["Codex"]["mcp-config"]["committed-file"] == ".codex/config.toml"


def test_zcode_json_writer_creates_nested_mcp_servers(tmp_path):
    path = tmp_path / ".zcode" / "config.json"
    log = SyncLog()

    _update_zcode_json_config(
        path, {"srv": {"type": "sse", "url": "https://x"}}, log, dry_run=False, allow_secrets=True,
    )

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written == {"mcp": {"servers": {"srv": {"type": "sse", "url": "https://x"}}}}


def test_zcode_json_writer_merges_into_existing_config(tmp_path):
    path = tmp_path / ".zcode" / "config.json"
    _write(path, json.dumps({"model": {"main": "glm-5.3"}, "mcp": {"other": True}}))
    log = SyncLog()

    _update_zcode_json_config(
        path, {"srv": {"type": "sse", "url": "https://x"}}, log, dry_run=False, allow_secrets=True,
    )

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["mcp"]["servers"] == {"srv": {"type": "sse", "url": "https://x"}}
    assert written["mcp"]["other"] is True  # unrelated keys under mcp preserved
    assert written["model"] == {"main": "glm-5.3"}  # unrelated top-level keys preserved

    # Re-run identical content → idempotent skip.
    log2 = SyncLog()
    _update_zcode_json_config(
        path, {"srv": {"type": "sse", "url": "https://x"}}, log2, dry_run=False, allow_secrets=True,
    )
    assert bool(log2.unchanged)


def test_kimicode_mcp_config_declares_kimi_json_format():
    # KC-1: KimiCode has no documented `type` key — remote transport is
    # discriminated by `transport: "sse"`, and the file key stays
    # `mcpServers` in .kimi-code/mcp.json. The dedicated `kimi-json`
    # format branch (instead of the former claude-settings reuse) owns
    # that spelling. No secrets-file (Kimi-native env indirection is a
    # P6 detail).
    repo_root = Path(__file__).resolve().parents[1]
    provider_config = load_providers_config(repo_root)
    mcp_cfg = provider_config["KimiCode"]["mcp-config"]
    assert mcp_cfg["format"] == "kimi-json"
    assert mcp_cfg["committed-file"] == ".kimi-code/mcp.json"
    assert "secrets-file" not in mcp_cfg


# ---------------------------------------------------------------------------
# Task 8 — MCP writer dispatch on mcp-config.format (AC-21/AC-23/AC-7/AC-9)
# ---------------------------------------------------------------------------


def test_build_connection_entry_kimi_json_uses_transport_sse():
    conn = {
        "type": "sse",
        "url": "{{URL}}",
        "headers": {"Authorization": "Bearer {{TOKEN}}"},
    }
    entry = _build_connection_entry(conn, None, "kimi-json")
    assert entry["transport"] == "sse"
    assert "type" not in entry
    assert entry["url"] == "${URL}"
    assert entry["headers"] == {"Authorization": "Bearer ${TOKEN}"}


def test_build_connection_entry_kimi_json_stdio_drops_type():
    conn = {
        "type": "stdio",
        "command": "npx",
        "args": ["-y", "kimi-mcp"],
        "env": {"API_KEY": "{{API_KEY}}"},
    }
    entry = _build_connection_entry(conn, None, "kimi-json")
    assert "type" not in entry
    assert entry["command"] == "npx"
    assert entry["args"] == ["-y", "kimi-mcp"]
    assert entry["env"] == {"API_KEY": "${API_KEY}"}


def test_write_provider_config_kimi_json_writes_mcp_servers(tmp_path):
    path = tmp_path / ".kimi-code" / "mcp.json"
    log = SyncLog()
    entries = {"srv": {"transport": "sse", "url": "${URL}", "headers": {"X": "${Y}"}}}

    _write_provider_config(path, entries, "kimi-json", log, dry_run=False, allow_secrets=True)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["mcpServers"] == entries


def test_write_provider_config_kimi_json_warns_on_unresolved_env_ref(tmp_path):
    """AC-8 (#843 F7): the committed KimiCode config emits inline ``${VAR}``
    references; because KimiCode's inline expansion is unverified, each
    affected server is flagged for manual validation.

    The warning must not contribute a ``log.action`` (``--check`` counts
    actions as "would write"), so the target file is pre-seeded identical and
    the write is a no-op — the warning fires while the action list stays empty.
    """
    path = tmp_path / ".kimi-code" / "mcp.json"
    entries = {
        "reqogniloom": {
            "transport": "sse",
            "url": "${MCP_REQOGNILOOM_URL}",
            "headers": {"Authorization": "Bearer ${MCP_REQOGNILOOM_TOKEN}"},
        }
    }
    _write(path, json.dumps({"mcpServers": entries}, indent=2) + "\n")
    log = SyncLog()

    _write_provider_config(path, entries, "kimi-json", log, dry_run=True, allow_secrets=True)

    joined = "\n".join(log.warnings)
    assert "UNVERIFIED" in joined
    assert "reqogniloom" in joined
    assert ".kimi-code/mcp.json" in joined
    assert "bearerTokenEnvVar" in joined

    assert log.unchanged
    assert log.actions == []


def test_write_provider_config_kimi_json_warns_on_stdio_env_value_ref(tmp_path):
    """AC-8: the warning must also cover ``${VAR}`` references nested in a
    stdio server's ``env`` **values** (not just ``url``/``headers``) — env
    values are exactly where KimiCode's unverified inline expansion would be
    relied upon, so the scan must be recursive over the entry, not keyed to
    the remote transports only."""
    path = tmp_path / ".kimi-code" / "mcp.json"
    entries = {
        "filesystem": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-filesystem"],
            "env": {"API_KEY": "${API_KEY}"},
        }
    }
    _write(path, json.dumps({"mcpServers": entries}, indent=2) + "\n")
    log = SyncLog()

    _write_provider_config(path, entries, "kimi-json", log, dry_run=True, allow_secrets=True)

    joined = "\n".join(log.warnings)
    assert "UNVERIFIED" in joined
    assert "filesystem" in joined
    assert ".kimi-code/mcp.json" in joined
    assert log.actions == []


def test_write_provider_config_kimi_json_non_dict_entries_do_not_crash(tmp_path):
    """AC-8 robustness: malformed registry entries (``None`` / bare scalars)
    must not crash the warning scan. ``json.dumps`` must stay total for any
    value type, so a non-dict entry simply produces no ``${VAR}`` match."""
    path = tmp_path / ".kimi-code" / "mcp.json"
    entries = {"empty": None, "scalar": "plain", "number": 7}
    _write(path, json.dumps({"mcpServers": entries}, indent=2) + "\n")
    log = SyncLog()

    _write_provider_config(path, entries, "kimi-json", log, dry_run=True, allow_secrets=True)

    assert not any("UNVERIFIED" in w for w in log.warnings)
    assert log.unchanged
    assert log.actions == []


def test_write_provider_config_kimi_json_no_warn_when_env_resolved(tmp_path):
    """AC-8: with secrets provided every ``${VAR}`` is resolved, so the
    KimiCode manual-validation warning must not fire."""
    conn = {
        "type": "sse",
        "url": "{{MCP_URL}}",
        "headers": {"Authorization": "Bearer {{TOKEN}}"},
    }
    secrets = {"MCP_URL": "https://mcp.example/sse", "TOKEN": "resolved-token"}
    entry = _build_connection_entry(conn, secrets, "kimi-json")
    assert "${" not in json.dumps(entry)

    path = tmp_path / ".kimi-code" / "mcp.json"
    log = SyncLog()
    _write_provider_config(
        path, {"reqogniloom": entry}, "kimi-json", log, dry_run=True, allow_secrets=True,
    )

    assert not any("UNVERIFIED" in w for w in log.warnings)


def test_write_provider_config_non_kimi_format_has_no_kimi_env_warning(tmp_path):
    """AC-8: the KimiCode-specific warning is format-keyed (``kimi-json``) and
    must not leak into other provider formats that also emit ``${VAR}``."""
    path = tmp_path / ".vscode" / "mcp.json"
    log = SyncLog()
    entries = {"srv": {"type": "http", "url": "${URL}", "headers": {"X": "${Y}"}}}

    _write_provider_config(path, entries, "vscode-settings", log, dry_run=True, allow_secrets=True)

    assert not any("UNVERIFIED" in w for w in log.warnings)


def test_build_connection_entry_antigravity_uses_url_without_type():
    """#1578: agy 1.5.30 documents `url` (legacy `serverUrl` accepted) and no
    `type` field for remote entries; the flags are data-driven via mcp-entry."""
    mcp_entry = {
        "omit-type": False,
        "remote-url-key": "url",
        "omit-remote-type": True,
    }
    conn = {"type": "sse", "url": "{{URL}}", "headers": {"X": "{{Y}}"}}
    entry = _build_connection_entry(conn, None, "antigravity-mcp-json", mcp_entry=mcp_entry)
    assert entry["url"] == "${URL}"
    assert "serverUrl" not in entry
    assert "type" not in entry
    assert entry["headers"] == {"X": "${Y}"}

    stdio = _build_connection_entry(
        {"type": "stdio", "command": "npx", "args": ["-y", "srv"]},
        None,
        "antigravity-mcp-json",
        mcp_entry=mcp_entry,
    )
    assert stdio["type"] == "stdio"
    assert stdio["command"] == "npx"


def test_remote_url_key_and_omit_remote_type_defaults_are_unchanged():
    """#1578: without the flags every other format keeps `url` + its `type`."""
    conn = {"type": "sse", "url": "{{URL}}", "headers": {"X": "{{Y}}"}}
    expectations = {
        "claude-settings": {"type": "sse", "url": "${URL}", "headers": {"X": "${Y}"}},
        "gemini-settings": {"type": "sse", "url": "${URL}", "headers": {"X": "${Y}"}},
        "opencode-json": {
            "type": "remote", "url": "{env:URL}", "headers": {"X": "{env:Y}"}, "enabled": True,
        },
        "vscode-settings": {
            "type": "http", "url": "${env:URL}", "headers": {"X": "${env:Y}"},
        },
        "kimi-json": {"transport": "sse", "url": "${URL}", "headers": {"X": "${Y}"}},
        "continue-yaml": {
            "type": "sse", "url": "${URL}", "requestOptions": {"headers": {"X": "${Y}"}},
        },
    }
    for fmt, expected in expectations.items():
        entry = _build_connection_entry(conn, None, fmt, mcp_entry=None)
        assert entry == expected, fmt
        assert "serverUrl" not in entry, fmt


def test_write_provider_config_antigravity_writes_mcp_servers(tmp_path):
    path = tmp_path / ".agents" / "mcp_config.json"
    log = SyncLog()
    entries = {"srv": {"url": "${URL}", "headers": {"X": "${Y}"}}}

    _write_provider_config(path, entries, "antigravity-mcp-json", log, dry_run=False, allow_secrets=True)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["mcpServers"] == entries


def test_build_connection_entry_opencode_json_v2_matches_v1_shape():
    """v2 keeps the v1 transport shape but drops the frozen v1 ``enabled`` flag.

    AC-C7 (spec 3.5): an active v2 server carries neither ``enabled`` nor
    ``disabled``; only ``opencode-json`` (v1) still emits ``enabled: true``.
    """
    conn = {
        "type": "stdio",
        "command": "npx",
        "args": ["-y", "srv"],
        "env": {"API_KEY": "{{API_KEY}}"},
    }
    v1 = _build_connection_entry(conn, None, "opencode-json")
    v2 = _build_connection_entry(conn, None, "opencode-json-v2")
    assert v1["enabled"] is True
    assert "enabled" not in v2
    assert {key: value for key, value in v1.items() if key != "enabled"} == v2
    assert v2["type"] == "local"
    assert v2["command"] == ["npx", "-y", "srv"]
    assert v2["environment"] == {"API_KEY": "{env:API_KEY}"}


def test_write_provider_config_opencode_json_v2_nests_mcp_servers(tmp_path):
    path = tmp_path / "opencode.json"
    log = SyncLog()
    # v2-shaped entry: no legacy 'enabled' (AC-C7) — the v2 validator reports it
    # as a finding since AC-C10, and the real builder never emits it.
    entries = {"srv": {"type": "remote", "url": "{env:URL}"}}

    _write_provider_config(path, entries, "opencode-json-v2", log, dry_run=False, allow_secrets=True)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written == {"mcp": {"servers": entries}}
    # nested servers object, NOT a flat server map under mcp
    assert "servers" in written["mcp"]
    assert "srv" not in written["mcp"]
    # the v2 validator accepts the generated shape (AC-21)
    assert validate_json_document(
        path.read_text(encoding="utf-8"), "opencode-json-v2", "opencode.json"
    ) == []


def test_write_provider_config_opencode_json_v2_replaces_flat_v1_mcp(tmp_path):
    path = tmp_path / "opencode.json"
    _write(path, json.dumps({"model": "m", "mcp": {"old": {"type": "remote"}}}))
    log = SyncLog()
    entries = {"srv": {"type": "remote", "url": "{env:URL}"}}

    _write_provider_config(path, entries, "opencode-json-v2", log, dry_run=False, allow_secrets=True)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["model"] == "m"  # unrelated top-level keys preserved
    assert written["mcp"] == {"servers": entries}  # flat v1 map replaced
    # a migrated document must satisfy the v2 contract — no flat key next to servers
    assert validate_json_document(
        path.read_text(encoding="utf-8"), "opencode-json-v2", "opencode.json"
    ) == []


def test_write_provider_config_opencode_json_v1_flat_byte_shape_frozen(tmp_path):
    path = tmp_path / "opencode.json"
    log = SyncLog()
    entries = {"srv": {"type": "remote", "enabled": True, "url": "{env:URL}"}}

    _write_provider_config(path, entries, "opencode-json", log, dry_run=False, allow_secrets=True)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written == {"mcp": entries}  # flat top-level mcp — unchanged v1 shape
    assert "servers" not in written["mcp"]
    # byte-exact serialization is frozen (AC-21)
    expected = json.dumps({"mcp": entries}, indent=2, ensure_ascii=False) + "\n"
    assert path.read_text(encoding="utf-8") == expected
    assert validate_json_document(
        path.read_text(encoding="utf-8"), "opencode-json", "opencode.json"
    ) == []


def test_build_connection_entry_continue_uses_request_options_headers():
    conn = {
        "type": "sse",
        "url": "{{URL}}",
        "headers": {"Authorization": "Bearer {{TOKEN}}"},
    }
    entry = _build_connection_entry(conn, None, "continue-yaml")
    assert entry["type"] == "sse"
    assert entry["url"] == "${URL}"
    assert "headers" not in entry
    assert entry["requestOptions"] == {"headers": {"Authorization": "Bearer ${TOKEN}"}}


def test_continue_writer_local_config_gets_name_version_and_request_options(tmp_path):
    path = tmp_path / ".continue" / "config.local.yaml"
    log = SyncLog()
    entries = {
        "honcho": {
            "type": "sse",
            "url": "${URL}",
            "requestOptions": {"headers": {"X": "${Y}"}},
        }
    }

    _update_continue_yaml_config(path, entries, log, dry_run=False, allow_secrets=True)

    parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert parsed["name"]
    assert parsed["version"]
    assert parsed["mcpServers"][0]["name"] == "honcho"
    assert parsed["mcpServers"][0]["requestOptions"]["headers"] == {"X": "${Y}"}

    content = path.read_text(encoding="utf-8")
    log2 = SyncLog()
    _update_continue_yaml_config(path, entries, log2, dry_run=False, allow_secrets=True)
    assert path.read_text(encoding="utf-8") == content
    assert bool(log2.unchanged)


def test_continue_writer_preserves_existing_name_version(tmp_path):
    path = tmp_path / ".continue" / "config.yaml"
    _write(path, "name: Local LLM Workspace\nversion: 1.0.0\nschema: v1\n")
    log = SyncLog()
    entries = {"honcho": {"type": "sse", "url": "${URL}"}}

    _update_continue_yaml_config(path, entries, log, dry_run=False, allow_secrets=True)

    text = path.read_text(encoding="utf-8")
    parsed = yaml.safe_load(text)
    assert parsed["name"] == "Local LLM Workspace"
    assert parsed["version"] == "1.0.0"
    # no duplicate top-level keys injected by the managed block
    assert len(re.findall(r"^name:", text, re.MULTILINE)) == 1
    assert len(re.findall(r"^version:", text, re.MULTILINE)) == 1


def test_write_provider_config_claude_settings_writes_kimicode_mcp_json(tmp_path):
    # Functional reuse check: format claude-settings writes the mcpServers
    # top-level key regardless of which provider directory the file lives in.
    path = tmp_path / ".kimi-code" / "mcp.json"
    log = SyncLog()
    entries = {"srv": {"type": "stdio", "command": "npx", "args": ["-y", "kimi-mcp"]}}

    _write_provider_config(path, entries, "claude-settings", log, dry_run=False, allow_secrets=True)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["mcpServers"] == entries
    assert any("mcpServers" in a for a in log.actions)


def test_write_provider_config_warns_and_skips_unknown_format(tmp_path):
    path = tmp_path / "config.unknown"
    log = SyncLog()

    _write_provider_config(
        path, {"srv": {"type": "sse", "url": "https://x"}}, "mystery-format",
        log, dry_run=False, allow_secrets=True,
    )

    assert not path.exists()
    assert any("unknown provider format 'mystery-format'" in w for w in log.warnings)


# ---------------------------------------------------------------------------
# Copilot agent-mode MCP (vscode-settings) — issue #674 Phase 3.3
# ---------------------------------------------------------------------------

def test_write_provider_config_vscode_settings_writes_servers_key(tmp_path):
    """VS Code agent-mode MCP (.vscode/mcp.json) uses a top-level {"servers": ...}
    key — NOT the Claude {"mcpServers": ...} shape."""
    path = tmp_path / ".vscode" / "mcp.json"
    log = SyncLog()
    entries = {"srv": {"type": "stdio", "command": "npx", "args": ["-y", "fs"]}}

    _write_provider_config(path, entries, "vscode-settings", log, dry_run=False, allow_secrets=True)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["servers"] == entries
    assert "mcpServers" not in written
    assert any("servers" in a for a in log.actions)


def test_write_provider_config_vscode_settings_idempotent(tmp_path):
    path = tmp_path / ".vscode" / "mcp.json"
    log = SyncLog()
    entries = {"srv": {"type": "stdio", "command": "npx", "args": ["-y", "fs"]}}

    _write_provider_config(path, entries, "vscode-settings", log, dry_run=False, allow_secrets=True)
    first = path.read_text(encoding="utf-8")

    log2 = SyncLog()
    _write_provider_config(path, entries, "vscode-settings", log2, dry_run=False, allow_secrets=True)
    assert bool(log2.unchanged)
    assert path.read_text(encoding="utf-8") == first


def test_vscode_settings_merges_managed_key_preserving_user_entries(tmp_path):
    """The shared JSON writer merges generated entries into the existing
    "servers" object (preserving manual server entries, issue #1592 C36)
    while unrelated top-level keys (e.g. VS Code "inputs") are preserved."""
    path = tmp_path / ".vscode" / "mcp.json"
    _write(path, json.dumps({"servers": {"mine": {"type": "stdio", "command": "x"}},
                             "inputs": [{"type": "promptString", "id": "k"}]}))
    log = SyncLog()

    _write_provider_config(
        path, {"srv": {"type": "stdio", "command": "npx"}},
        "vscode-settings", log, dry_run=False, allow_secrets=True,
    )

    written = json.loads(path.read_text(encoding="utf-8"))
    assert set(written["servers"]) == {"srv", "mine"}
    assert written["servers"]["mine"] == {"type": "stdio", "command": "x"}
    assert written["inputs"] == [{"type": "promptString", "id": "k"}]  # preserved


def test_generate_provider_configs_vscode_settings_wires_committed_placeholders(tmp_path):
    """Full pipeline: {{VAR}} → ${env:VAR} (VS Code-native expansion) in the
    committed .vscode/mcp.json; sse entries map to VS Code's "http" type;
    no secrets-file → no local file is generated."""
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"

    _write_mcp_catalog(agent_meta_root, {
        "search": {
            "connection": {
                "type": "sse",
                "url": "{{SEARCH_URL}}",
                "headers": {"Authorization": "Bearer {{SEARCH_TOKEN}}"},
            },
        },
        "local-fs": {
            "connection": {
                "type": "stdio",
                "command": "npx",
                "args": ["-y", "fs"],
                "env": {"API_KEY": "{{API_KEY}}"},
            },
        },
    })

    config = {"mcp-servers": ["search", "local-fs"], "platforms": []}
    provider_config = {
        "Copilot": {
            "mcp-config": {
                "committed-file": ".vscode/mcp.json",
                "format": "vscode-settings",
            }
        }
    }
    log = SyncLog()

    generate_provider_configs(
        agent_meta_root, project_root, config, provider_config, log,
        dry_run=False, provider="Copilot",
    )

    mcp_json_path = project_root / ".vscode" / "mcp.json"
    assert mcp_json_path.exists()
    written = json.loads(mcp_json_path.read_text(encoding="utf-8"))

    search = written["servers"]["search"]
    assert search["type"] == "http"  # VS Code deprecates the legacy "sse" type
    assert search["url"] == "${env:SEARCH_URL}"
    assert search["headers"]["Authorization"] == "Bearer ${env:SEARCH_TOKEN}"

    local_fs = written["servers"]["local-fs"]
    assert local_fs["type"] == "stdio"
    assert local_fs["command"] == "npx"
    assert local_fs["env"] == {"API_KEY": "${env:API_KEY}"}

    # No secrets-file strategy → no local file may be generated.
    assert not (project_root / ".vscode" / "mcp.local.json").exists()


def test_copilot_mcp_config_wiring_in_real_registry():
    """The real config/ai-providers.yaml Copilot block: mcp capability on,
    .vscode/mcp.json committed (VS Code agent-mode shape), NO secrets-file
    (committed ${env:VAR} placeholders keep secrets out — Codex block shows
    the equivalent no-secrets-file precedent), and `.vscode/` NOT claimed as
    a provider root (shared editor directory, not Copilot-only)."""
    repo_root = Path(__file__).resolve().parents[1]
    provider_config = load_providers_config(repo_root)
    copilot = provider_config["Copilot"]
    assert "mcp" in copilot["capabilities"]
    mcp_cfg = copilot["mcp-config"]
    assert mcp_cfg["format"] == "vscode-settings"
    assert mcp_cfg["committed-file"] == ".vscode/mcp.json"
    assert "secrets-file" not in mcp_cfg
    assert ".vscode/" not in copilot.get("provider_root_dirs", [])


# --- issue #810: no unresolved {{VAR}} placeholders in generated output -----

_PLACEHOLDER_RE = re.compile(r"\{\{[A-Z0-9_]+\}\}")


def _write_plugin_catalog(agent_meta_root: Path, servers: dict) -> None:
    """Write a minimal config/plugin-catalog.yaml with the given servers."""
    plugins = {name: {**sdef, "kind": "mcp-server"} for name, sdef in servers.items()}
    _write(
        agent_meta_root / "config" / "plugin-catalog.yaml",
        yaml.dump({"plugins": plugins}),
    )


def test_generate_rule_content_resolves_connection_placeholders():
    """Issue #810: registry connection placeholders must render as committed
    env references, never as raw placeholder literals."""
    server_def = {
        "description": "demo",
        "connection": {
            "type": "sse",
            "url": "{{MCP_DEMO_URL}}/sse",
            "headers": {"Authorization": "Bearer {{MCP_DEMO_TOKEN}}"},
        },
    }
    content = _generate_rule_content("demo", server_def)

    assert not _PLACEHOLDER_RE.search(content)
    assert "- URL: `${MCP_DEMO_URL}/sse`" in content


def test_generate_rule_content_compact_mode_has_no_placeholders():
    """The compact (embedded-context) variant must not leak placeholders either."""
    server_def = {
        "description": "demo",
        "connection": {"type": "sse", "url": "{{MCP_DEMO_URL}}"},
    }
    content = _generate_rule_content("demo", server_def, compact=True)

    assert not _PLACEHOLDER_RE.search(content)
    assert "**Verbindungstyp:** `sse`" in content


def test_sync_mcp_artifacts_emit_no_placeholder_literals(tmp_path):
    """End-to-end: a sync of an active server whose connection uses declared
    ``secrets:`` variables produces zero ``{{VAR}}`` literals and no warning."""
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_plugin_catalog(agent_meta_root, {
        "honcho": {
            "description": "honcho",
            "connection": {
                "type": "sse",
                "url": "{{MCP_HONCHO_URL}}",
                "headers": {"Authorization": "Bearer {{MCP_HONCHO_API_KEY}}"},
            },
            "secrets": ["MCP_HONCHO_URL", "MCP_HONCHO_API_KEY"],
        },
    })
    log = SyncLog()

    generate_mcp_artifacts(
        agent_meta_root, project_root,
        {"mcp-servers": ["honcho"], "platforms": []},
        {"Claude": {"has_rules": True}}, log, dry_run=False, provider="Claude",
    )

    rule = project_root / ".claude" / "rules" / "mcp-honcho.md"
    assert rule.exists()
    text = rule.read_text(encoding="utf-8")
    assert not _PLACEHOLDER_RE.search(text)
    assert "${MCP_HONCHO_URL}" in text
    # Declared variables are expected env references — no undefined warning.
    assert not any("MCP_HONCHO_URL" in w for w in log.warnings)


def test_sync_mcp_artifacts_warn_on_undeclared_connection_var(tmp_path):
    """Issue #810: a connection placeholder missing from ``secrets:`` is a
    genuinely undefined MCP variable — sync warns and still never ships the
    raw literal."""
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_plugin_catalog(agent_meta_root, {
        "orphan": {
            "description": "orphan",
            "connection": {"type": "sse", "url": "{{MCP_UNDEFINED_URL}}"},
            "secrets": [],
        },
    })
    log = SyncLog()

    generate_mcp_artifacts(
        agent_meta_root, project_root,
        {"mcp-servers": ["orphan"], "platforms": []},
        {"Claude": {"has_rules": True}}, log, dry_run=False, provider="Claude",
    )

    rule = project_root / ".claude" / "rules" / "mcp-orphan.md"
    text = rule.read_text(encoding="utf-8")
    assert not _PLACEHOLDER_RE.search(text)
    assert "${MCP_UNDEFINED_URL}" in text
    assert any(
        "MCP_UNDEFINED_URL" in w and "secrets:" in w for w in log.warnings
    ), log.warnings


# --- #1080 / D17: python3 for repo-owned stdio servers + interpreter fallback


def test_catalog_stdio_commands_use_python3():
    from scripts.lib.registry_query import load_mcp_registry

    repo_root = Path(__file__).resolve().parents[1]
    for name, server in load_mcp_registry(repo_root).items():
        conn = server.get("connection") or {}
        if conn.get("type") == "stdio":
            assert conn.get("command") != "python", name


def _entry():
    return {"type": "stdio", "command": "python3", "args": ["a.py"]}


def test_stdio_command_falls_back_when_python3_missing(monkeypatch):
    import scripts.lib.mcp_provider_config as mpc

    monkeypatch.setattr(mpc.shutil, "which", lambda c: "/x/python" if c == "python" else None)
    entry = mpc._build_connection_entry(_entry(), None, resolve_interpreter=True)
    assert entry["command"] == "python"


def test_stdio_command_unchanged_when_python3_present(monkeypatch):
    import scripts.lib.mcp_provider_config as mpc

    monkeypatch.setattr(mpc.shutil, "which", lambda c: "/x/" + c)
    entry = mpc._build_connection_entry(_entry(), None, resolve_interpreter=True)
    assert entry["command"] == "python3"


def test_stdio_command_unchanged_when_nothing_resolves(monkeypatch):
    import scripts.lib.mcp_provider_config as mpc

    monkeypatch.setattr(mpc.shutil, "which", lambda c: None)
    entry = mpc._build_connection_entry(_entry(), None, resolve_interpreter=True)
    assert entry["command"] == "python3"


def test_committed_config_keeps_catalog_command_independent_of_host(monkeypatch, tmp_path):
    """#1080/D17: a committed provider config is byte-stable across hosts.

    ``_resolve_stdio_command`` is host-local, so it must never reach a tracked
    output (``opencode.json``): a host without ``python3`` would otherwise
    rewrite the committed file to ``python`` and ``sync.py --check`` would drift
    on every platform. The local/gitignored secrets path still resolves.
    """
    import scripts.lib.mcp_provider_config as mpc

    agent_meta_root = tmp_path / "agent-meta"
    _write_mcp_catalog(agent_meta_root, {
        "viz": {
            "connection": {"type": "stdio", "command": "python3", "args": ["viz.py"]},
        }
    })
    config = {"mcp-servers": ["viz"], "platforms": []}
    provider_config = {
        "Opencode": {
            "mcp-config": {
                "committed-file": "opencode.json",
                "secrets-file": ".opencode/mcp.local.json",
                "format": "opencode-json",
            }
        }
    }

    renders = []
    for which in (lambda c: None, lambda c: "/x/" + c):
        project_root = tmp_path / ("project-" + ("python" if which("python3") is None else "python3"))
        monkeypatch.setattr(mpc.shutil, "which", which)
        generate_provider_configs(
            agent_meta_root, project_root, config, provider_config, SyncLog(),
            dry_run=False, provider="Opencode",
        )
        renders.append((project_root / "opencode.json").read_text(encoding="utf-8"))

    assert renders[0] == renders[1], "the committed config must not depend on host PATH"
    assert json.loads(renders[0])["mcp"]["viz"]["command"] == ["python3", "viz.py"]


def test_explicit_disable_beats_platform_bundle():
    from scripts.lib.registry_query import resolve_active_mcp_servers

    root = Path(__file__).resolve().parent.parent
    registry = {"viz-logger": {"enabled-by-default": True}}
    cfg = {"platforms": ["agent-meta"], "plugins": {"viz-logger": {"enabled": False}}}
    assert "viz-logger" not in resolve_active_mcp_servers(cfg, root, None, registry=registry)
    # control: no explicit entry -> bundle default still activates it
    cfg = {"platforms": ["agent-meta"], "plugins": {}}
    assert "viz-logger" in resolve_active_mcp_servers(cfg, root, None, registry=registry)


# --- #814: optional stdio ``cwd`` + unknown connection keys ------------------
#
# The builder used to consume only ``command``/``args``/``env`` of a stdio
# connection block, so a ``cwd`` in the catalog was dropped with no warning.
# ``cwd`` is now emitted for both shapes (opencode array ``command`` and the
# generic ``command``/``args``) and every key outside ``_CONNECTION_KEYS`` is
# reported by ``unknown_connection_keys`` (consumed by ``--validate``).


def test_stdio_cwd_emitted_for_generic_format():
    conn = {"type": "stdio", "command": "x", "args": [], "cwd": "/abs/repo"}
    entry = _build_connection_entry(conn, None, "claude-settings")
    assert entry["command"] == "x"
    assert entry["cwd"] == "/abs/repo"


def test_stdio_cwd_emitted_for_opencode_json():
    conn = {"type": "stdio", "command": "x", "args": ["-y"], "cwd": "/abs/repo"}
    entry = _build_connection_entry(conn, None, "opencode-json")
    assert entry["command"] == ["x", "-y"]
    assert entry["cwd"] == "/abs/repo"


def test_stdio_cwd_emitted_for_opencode_json_v2():
    conn = {"type": "stdio", "command": "x", "cwd": "/abs/repo"}
    entry = _build_connection_entry(conn, None, "opencode-json-v2")
    assert entry["command"] == ["x"]
    assert entry["cwd"] == "/abs/repo"


def test_stdio_cwd_absent_emits_no_key():
    """No key, no empty string, no invented default."""
    for fmt in ("claude-settings", "opencode-json", "opencode-json-v2"):
        entry = _build_connection_entry(
            {"type": "stdio", "command": "x", "args": []}, None, fmt
        )
        assert "cwd" not in entry, fmt


def test_stdio_empty_cwd_emits_no_key():
    for fmt in ("claude-settings", "opencode-json"):
        entry = _build_connection_entry(
            {"type": "stdio", "command": "x", "cwd": ""}, None, fmt
        )
        assert "cwd" not in entry, fmt


def test_stdio_cwd_placeholder_stays_placeholder_in_committed_render():
    """A committed config must stay host-independent: ``{{VAR}}`` survives as
    the format's env-reference form, never as a resolved path."""
    conn = {"type": "stdio", "command": "x", "cwd": "{{MCP_REPO_ROOT}}"}

    generic = _build_connection_entry(conn, None, "claude-settings")
    assert generic["cwd"] == "${MCP_REPO_ROOT}"

    opencode = _build_connection_entry(conn, None, "opencode-json")
    assert opencode["cwd"] == "{env:MCP_REPO_ROOT}"


def test_stdio_cwd_placeholder_resolves_in_secrets_render():
    conn = {"type": "stdio", "command": "x", "cwd": "{{MCP_REPO_ROOT}}"}
    secrets = {"MCP_REPO_ROOT": "/home/someone/repo"}

    generic = _build_connection_entry(conn, secrets, "claude-settings")
    assert generic["cwd"] == "/home/someone/repo"

    opencode = _build_connection_entry(conn, secrets, "opencode-json")
    assert opencode["cwd"] == "/home/someone/repo"


def test_stdio_cwd_is_not_host_resolved():
    """``cwd`` never goes through ``_resolve_stdio_command``/``Path.cwd()``."""
    entry = _build_connection_entry(
        {"type": "stdio", "command": "python3", "cwd": "relative/dir"},
        None,
        "claude-settings",
        resolve_interpreter=True,
    )
    assert entry["cwd"] == "relative/dir"


# --- #814 review F5: ``cwd`` is gated by the ``cwd-capable`` format trait ----
#
# An unverified format must not receive the key at all: a strict provider schema
# rejects the *whole* server entry on an unknown key, which would be a silent
# breakage on a future catalog edit. ``--validate`` reports the drop
# (``mcp_health.validate_mcp_health``).


def test_cwd_capable_formats_match_the_verified_evidence():
    """Only formats with a verified stdio ``cwd`` key carry the trait."""
    from scripts.lib.mcp_provider_config import cwd_capable_formats

    assert cwd_capable_formats() == frozenset({
        "opencode-json",      # #814 AC-1
        "opencode-json-v2",   # #814 AC-1
        "claude-settings",    # #814 AC-1 (.mcp.json command/args/cwd)
        "kimi-json",          # docs/providers/kimi-code.md:103
        "zcode-json",         # evidence 2026-09-30-runtime-codex-kimi-zcode.md:112
    })


@pytest.mark.parametrize(
    "fmt",
    ["continue-yaml", "gemini-settings", "antigravity-mcp-json",
     "vscode-settings", "codex-toml-mcp"],
)
def test_stdio_cwd_not_emitted_for_unverified_format(fmt):
    entry = _build_connection_entry(
        {"type": "stdio", "command": "x", "args": [], "cwd": "/abs/repo"}, None, fmt
    )
    assert "cwd" not in entry, fmt
    # the rest of the entry is unchanged
    assert entry["command"] in ("x", ["x"])


def test_cwd_trait_is_reported_for_every_format_key_in_the_writer():
    """Every writer format is a key of ``_FORMAT_TRAITS`` (trait table complete)."""
    from scripts.lib.mcp_provider_config import _FORMAT_TRAITS, _FORMAT_WRITERS

    assert set(_FORMAT_TRAITS) == set(_FORMAT_WRITERS)


def test_unknown_connection_keys_returns_sorted_unknown_keys():
    from scripts.lib.mcp_provider_config import unknown_connection_keys

    conn = {"type": "stdio", "command": "x", "zeta": 1, "alpha": 2}
    assert unknown_connection_keys(conn) == ["alpha", "zeta"]


def test_unknown_connection_keys_known_keys_only():
    from scripts.lib.mcp_provider_config import unknown_connection_keys

    conn = {
        "type": "stdio",
        "command": "x",
        "args": [],
        "env": {},
        "url": "https://x.test/mcp",
        "headers": {},
        "cwd": "/x",
        "disabled": True,
        "timeout": {"startup": 1},
        "oauth": {"client_id": "id"},
    }
    assert unknown_connection_keys(conn) == []


def test_unknown_connection_keys_tolerates_non_dict():
    from scripts.lib.mcp_provider_config import unknown_connection_keys

    assert unknown_connection_keys("sse") == []
    assert unknown_connection_keys(None) == []
    assert unknown_connection_keys(["type"]) == []


def test_catalog_has_no_unknown_connection_keys():
    """No noise: every shipped catalog connection uses understood keys."""
    from scripts.lib.registry_query import load_mcp_registry
    from scripts.lib.mcp_provider_config import unknown_connection_keys

    repo_root = Path(__file__).resolve().parents[1]
    offenders = {
        name: unknown_connection_keys(server.get("connection"))
        for name, server in load_mcp_registry(repo_root).items()
        if unknown_connection_keys(server.get("connection"))
    }
    assert offenders == {}


def test_generate_mcp_artifacts_resolves_agent_meta_root_without_secret_warning(tmp_path):
    """Issue #1709: repo-owned stdio script path must resolve to the agent-meta
    root (submodule consumer scenario) and must not be treated as a secret."""
    agent_meta_root = tmp_path / "project" / ".agent-meta"
    project_root = tmp_path / "project"
    _write_plugin_catalog(agent_meta_root, {
        "viz-logger": {
            "description": "viz",
            "origin-type": "repo-owned-process",
            "availability-probe": "file-exists",
            "probe-path": "{{AGENT_META_ROOT}}/scripts/viz-logger.py",
            "connection": {
                "type": "stdio",
                "command": "python3",
                "args": ["{{AGENT_META_ROOT}}/scripts/viz-logger.py", "--mcp"],
            },
            "secrets": [],
        },
    })
    config = {"mcp-servers": ["viz-logger"], "platforms": []}
    provider_config = {"Claude": {"has_rules": True}}
    log = SyncLog()

    generate_mcp_artifacts(
        agent_meta_root, project_root, config, provider_config, log,
        dry_run=False, provider="Claude",
    )

    rule = project_root / ".claude" / "rules" / "mcp-viz-logger.md"
    text = rule.read_text(encoding="utf-8")
    assert ".agent-meta/scripts/viz-logger.py --mcp" in text
    assert "{{AGENT_META_ROOT}}" not in text
    assert "${AGENT_META_ROOT}" not in text
    assert not any("AGENT_META_ROOT" in w for w in log.warnings)


def test_generate_provider_configs_resolves_agent_meta_root_for_repo_owned_submodule(tmp_path):
    """Issue #1709: provider config must resolve repo-owned script path relative
    to project root in a submodule consumer scenario."""
    agent_meta_root = tmp_path / "project" / ".agent-meta"
    project_root = tmp_path / "project"
    _write_plugin_catalog(agent_meta_root, {
        "viz-logger": {
            "description": "viz",
            "origin-type": "repo-owned-process",
            "availability-probe": "file-exists",
            "probe-path": "{{AGENT_META_ROOT}}/scripts/viz-logger.py",
            "connection": {
                "type": "stdio",
                "command": "python3",
                "args": ["{{AGENT_META_ROOT}}/scripts/viz-logger.py", "--mcp"],
            },
            "secrets": [],
        },
    })
    config = {"mcp-servers": ["viz-logger"], "platforms": []}
    provider_config = {
        "Claude": {
            "mcp-config": {
                "committed-file": ".mcp.json",
                "format": "claude-settings",
            }
        }
    }
    log = SyncLog()

    generate_provider_configs(
        agent_meta_root, project_root, config, provider_config, log,
        dry_run=False, provider="Claude",
    )

    written = json.loads((project_root / ".mcp.json").read_text(encoding="utf-8"))
    entry = written["mcpServers"]["viz-logger"]
    assert entry["command"] == "python3"
    assert entry["args"] == [".agent-meta/scripts/viz-logger.py", "--mcp"]
    assert not any("AGENT_META_ROOT" in w for w in log.warnings)
