"""Regression tests for issue #1592 correctness cluster (WP3).

Covers C2, C3, C6, C7, C8, C9, C36 and C37 with one focused positive and/or
negative test per finding.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from lib.generated_file_drift import (
    PLATFORM_DEFAULTS_RESOLVED_REL,
    _load_hashes,
    _save_hashes,
    capture_generated_file_hashes,
    content_hash,
)
from lib.hooks import _update_settings_hooks
from lib.issue_conventions import ISSUE_LABELS_DOC_REL
from lib.json_persistence import load_json_document
from lib.log import SyncLog
from lib.mcp_provider_config import _update_json_config
from lib.opencode_v2_config import (
    sync_opencode_mcp_managed,
    sync_opencode_v2_managed_keys,
)


def _write(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# C2 — extension drift scan must survive unreadable / non-UTF-8 files
# ---------------------------------------------------------------------------


def test_extension_drift_scan_skips_unreadable_file_and_reports_valid_drift(tmp_path):
    from lib.cli_commands import _collect_extension_drift_findings

    ext_dir = tmp_path / ".claude" / "3-project"
    ext_dir.mkdir(parents=True)
    (ext_dir / "am-broken-ext.md").write_bytes(b"\xff\xfe\x00not utf-8")
    (ext_dir / "am-valid-ext.md").write_text(
        "<!-- agent-meta:managed-begin v=deadbeefdead -->\nold body\n"
        "<!-- agent-meta:managed-end -->\n",
        encoding="utf-8",
    )

    log = SyncLog()
    findings = _collect_extension_drift_findings(tmp_path, False, log)

    assert [f.file for f in findings] == ["am-valid-ext.md"]
    assert any("am-broken-ext.md" in w for w in log.warnings)


# ---------------------------------------------------------------------------
# C3 — snippet stale cleanup is fail-closed without a managed index
# ---------------------------------------------------------------------------


def _snippet_config() -> dict:
    return {"variables": {"TESTER_SNIPPETS_PATH": "tester/sample.md"}}


def _snippet_roots(tmp_path: Path) -> tuple[Path, Path]:
    am_root = tmp_path / "agent-meta"
    _write(am_root, "snippets/tester/sample.md", "---\nsnippet: sample\n---\nbody\n")
    return am_root, tmp_path / "project"


def test_snippet_cleanup_without_managed_index_deletes_nothing(tmp_path):
    from lib.context import sync_snippets_for_provider

    am_root, project_root = _snippet_roots(tmp_path)
    target_root = project_root / ".claude" / "snippets"
    _write(target_root, "manual.md", "hand-written\n")

    sync_snippets_for_provider(
        am_root, project_root, _snippet_config(), SyncLog(), False,
        "Claude", {"Claude": {"snippets_dir": ".claude/snippets"}},
    )

    assert (target_root / "manual.md").exists()
    assert (target_root / "tester" / "sample.md").exists()
    index = target_root / ".agent-meta-managed"
    assert "tester/sample.md" in index.read_text(encoding="utf-8").splitlines()


def test_snippet_cleanup_with_managed_index_deletes_only_managed_stale(tmp_path):
    from lib.context import sync_snippets_for_provider

    am_root, project_root = _snippet_roots(tmp_path)
    target_root = project_root / ".claude" / "snippets"
    _write(target_root, "tester/obsolete.md", "old\n")
    _write(target_root, "manual.md", "hand-written\n")
    _write(target_root, ".agent-meta-managed", "tester/obsolete.md\n")

    sync_snippets_for_provider(
        am_root, project_root, _snippet_config(), SyncLog(), False,
        "Claude", {"Claude": {"snippets_dir": ".claude/snippets"}},
    )

    assert not (target_root / "tester" / "obsolete.md").exists()
    assert (target_root / "manual.md").exists()
    assert (target_root / "tester" / "sample.md").exists()


# ---------------------------------------------------------------------------
# C6 — explicit null dir keys behave like the default (not "not set")
# ---------------------------------------------------------------------------


def test_scan_injection_drift_tolerates_explicit_null_dirs(tmp_path):
    from lib.external_tools_drift import scan_injection_drift

    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write(agent_meta_root, "config/plugin-catalog.yaml", "version: '1.0.0'\nplugins: {}\n")
    provider_config = {
        "Claude": {
            "skills_dir": None, "hooks_dir": None, "rules_dir": None,
            "agents_dir": None, "has_hooks": True, "has_rules": True,
        },
    }

    findings = scan_injection_drift(agent_meta_root, project_root, {}, provider_config)

    assert findings == {"Claude": []}


def test_render_drift_artifacts_tolerates_explicit_null_rules_dir(tmp_path):
    from lib.external_tools_drift import render_injection_drift_artifacts

    project_root = tmp_path / "project"
    findings = {"Claude": [
        {"path": ".claude/skills/rogue", "kind": "skill", "tool": None},
    ]}
    provider_config = {"Claude": {"has_rules": True, "rules_dir": None}}

    render_injection_drift_artifacts(findings, project_root, provider_config, SyncLog(), False)

    assert (project_root / ".claude" / "rules" / "external-tools-drift.md").exists()


# ---------------------------------------------------------------------------
# C7 — capture_generated_file_hashes tolerates unreadable/non-UTF-8 files
# ---------------------------------------------------------------------------


def _claude_provider_config() -> dict:
    return {"Claude": {
        "agents_dir": ".claude/agents", "skills_dir": ".claude/skills",
        "hooks_dir": ".claude/hooks", "rules_dir": ".claude/rules",
        "commands_dir": ".claude/commands",
        "has_hooks": True, "has_rules": True, "has_commands": True,
    }}


def test_capture_generated_file_hashes_skips_unreadable_files_and_keeps_baseline(tmp_path):
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "fresh content")
    broken = project_root / ".claude" / "agents" / "broken.md"
    broken.write_bytes(b"\xff\xfe")
    _write(project_root, ".claude/agents/.agent-meta-managed", "developer.md\nbroken.md\n")
    resolved = project_root / PLATFORM_DEFAULTS_RESOLVED_REL
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_bytes(b"\xff\xfe")
    labels = project_root / ISSUE_LABELS_DOC_REL
    labels.parent.mkdir(parents=True, exist_ok=True)
    labels.write_bytes(b"\xff\xfe")
    _save_hashes(project_root, {
        ".claude/agents/broken.md": "old-broken",
        PLATFORM_DEFAULTS_RESOLVED_REL: "old-resolved",
        ISSUE_LABELS_DOC_REL: "old-labels",
    }, dry_run=False)

    capture_generated_file_hashes(
        tmp_path / "agent-meta", project_root, {}, _claude_provider_config(), dry_run=False,
    )

    hashes = _load_hashes(project_root)
    assert hashes[".claude/agents/developer.md"] == content_hash("fresh content")
    assert hashes.get(".claude/agents/broken.md") == "old-broken"
    assert hashes.get(PLATFORM_DEFAULTS_RESOLVED_REL) == "old-resolved"
    assert hashes.get(ISSUE_LABELS_DOC_REL) == "old-labels"


# ---------------------------------------------------------------------------
# C8 — valid JSON of the wrong shape must not crash the hooks merge
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("payload", [
    "[]",
    json.dumps({"hooks": None}),
    json.dumps({"hooks": []}),
    json.dumps({"hooks": {"PreToolUse": "not-a-list"}}),
])
def test_update_settings_hooks_wrong_shape_warns_and_leaves_file_unchanged(tmp_path, payload):
    settings = _write(tmp_path, ".claude/settings.json", payload)
    log = SyncLog()
    entries = [{"name": "x.sh", "event": "PreToolUse", "file": "x.sh"}]

    _update_settings_hooks(
        tmp_path, set(), {"x.sh"}, entries, log, dry_run=False,
    )

    assert settings.read_text(encoding="utf-8") == payload
    assert log.warnings


def test_update_settings_hooks_valid_shape_still_merges(tmp_path):
    _write(
        tmp_path, ".claude/settings.json",
        json.dumps({"permissions": {"allow": ["Bash"]}, "hooks": {}}),
    )
    log = SyncLog()
    entries = [{"name": "x.sh", "event": "PreToolUse", "file": "x.sh"}]

    _update_settings_hooks(tmp_path, set(), {"x.sh"}, entries, log, dry_run=False)

    written = json.loads((tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert written["permissions"] == {"allow": ["Bash"]}
    assert written["hooks"]["PreToolUse"][0]["hooks"][0]["command"].endswith("x.sh")


# ---------------------------------------------------------------------------
# C9 — load_json_document tolerates invalid UTF-8 bytes
# ---------------------------------------------------------------------------


def test_load_json_document_returns_default_on_unicode_decode_error(tmp_path):
    path = tmp_path / "state.json"
    path.write_bytes(b"\xff\xfe\x00")

    assert load_json_document(path, default={"fallback": True}) == {"fallback": True}


def test_load_json_document_reads_valid_document(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"ok": true}', encoding="utf-8")

    assert load_json_document(path, default={}) == {"ok": True}


# ---------------------------------------------------------------------------
# C36 — JSON MCP config update merges instead of replacing manual servers
# ---------------------------------------------------------------------------


def test_update_json_config_preserves_manual_mcp_entries(tmp_path):
    path = _write(
        tmp_path, ".mcp.json",
        json.dumps({
            "mcpServers": {
                "manual": {"command": "manual-server"},
                "generated": {"command": "stale-generated"},
            },
            "other": 1,
        }),
    )
    generated = {"generated": {"command": "fresh-generated"}}

    _update_json_config(
        path, "mcpServers", generated, SyncLog(), dry_run=False, allow_secrets=True,
    )

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["mcpServers"]["manual"] == {"command": "manual-server"}
    assert written["mcpServers"]["generated"] == {"command": "fresh-generated"}
    assert written["other"] == 1


def test_update_json_config_writes_entries_when_section_missing(tmp_path):
    path = tmp_path / ".mcp.json"
    generated = {"srv": {"command": "srv"}}

    _update_json_config(
        path, "mcpServers", generated, SyncLog(), dry_run=False, allow_secrets=True,
    )

    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["mcpServers"] == generated


# ---------------------------------------------------------------------------
# C37 — opencode v2 writers warn instead of raising on escaping state path
# ---------------------------------------------------------------------------


def _v2_provider_config(committed_file: str) -> dict:
    return {
        "Opencode": {
            "primary-role": "orchestrator",
            "mcp-config": {
                "committed-file": committed_file,
                "format": "opencode-json-v2",
                "surface-formats": {"v1": "opencode-json", "v2": "opencode-json-v2"},
            },
            "agent-transform": {"frontmatter-mechanism": "opencode-native-v2"},
        },
    }


def test_managed_keys_writer_absolute_committed_file_warns_instead_of_raising(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    pc = _v2_provider_config(str(tmp_path / "outside" / "opencode.json"))
    log = SyncLog()

    sync_opencode_v2_managed_keys(
        project, {"provider-options": {"Opencode": {"experimental-subagent-depth": 3}}},
        "Opencode", pc, tmp_path / "agent-meta", log, dry_run=False,
        claimed_files=set(),
    )

    assert any("unresolved state path" in w for w in log.warnings)
    assert not (tmp_path / "outside").exists()


def test_mcp_writer_absolute_committed_file_warns_instead_of_raising(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    pc = _v2_provider_config(str(tmp_path / "outside" / "opencode.json"))
    log = SyncLog()

    sync_opencode_mcp_managed(
        project, pc, "Opencode", {"srv": {"type": "remote", "url": "{env:URL}"}},
        log, dry_run=False,
    )

    assert any("unresolved state path" in w for w in log.warnings)
    assert not (tmp_path / "outside").exists()


def test_mcp_writer_valid_relative_committed_file_writes_servers(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    pc = _v2_provider_config("opencode.json")
    entries = {"srv": {"type": "remote", "url": "{env:URL}"}}

    sync_opencode_mcp_managed(project, pc, "Opencode", entries, SyncLog(), dry_run=False)

    written = json.loads((project / "opencode.json").read_text(encoding="utf-8"))
    assert written["mcp"]["servers"] == entries
