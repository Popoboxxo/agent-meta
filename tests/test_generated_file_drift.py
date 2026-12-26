"""Tests for scripts/lib/generated_file_drift.py.

Detects when a sync.py-generated file (anything tracked via
.agent-meta-managed) was manually edited since the last sync, via a
content-hash sidecar store. Warn-only -- write behavior is unaffected.
Spec: docs/superpowers/specs/2026-09-07-generated-file-drift-detection-design.md
"""
from __future__ import annotations

from pathlib import Path

from scripts.lib.generated_file_drift import (
    _hashes_path,
    _load_allowlist_patterns,
    _load_hashes,
    _save_hashes,
    is_allowlisted,
    is_drift_detection_enabled,
)


def test_hashes_path_is_meta_config_generated_file_hashes_json(tmp_path: Path) -> None:
    assert _hashes_path(tmp_path) == tmp_path / ".meta-config" / "generated-file-hashes.json"


def test_load_hashes_returns_empty_dict_when_file_absent(tmp_path: Path) -> None:
    assert _load_hashes(tmp_path) == {}


def test_save_then_load_hashes_round_trips(tmp_path: Path) -> None:
    _save_hashes(tmp_path, {".claude/agents/developer.md": "abc123"}, dry_run=False)
    assert _load_hashes(tmp_path) == {".claude/agents/developer.md": "abc123"}


def test_save_hashes_is_noop_in_dry_run(tmp_path: Path) -> None:
    _save_hashes(tmp_path, {"x": "y"}, dry_run=True)
    assert not _hashes_path(tmp_path).exists()


def test_load_hashes_returns_empty_dict_on_malformed_json(tmp_path: Path) -> None:
    path = _hashes_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text("not json", encoding="utf-8")
    assert _load_hashes(tmp_path) == {}


def test_load_allowlist_patterns_returns_empty_list_when_file_absent(tmp_path: Path) -> None:
    assert _load_allowlist_patterns(tmp_path) == []


def test_load_allowlist_patterns_reads_yaml_list(tmp_path: Path) -> None:
    meta = tmp_path / ".meta-config"
    meta.mkdir()
    (meta / "drift-allowlist.yaml").write_text(
        "allow-edits:\n  - .claude/commands/my-cmd.md\n  - .opencode/rules/*.md\n",
        encoding="utf-8",
    )
    assert _load_allowlist_patterns(tmp_path) == [
        ".claude/commands/my-cmd.md", ".opencode/rules/*.md",
    ]


def test_is_allowlisted_matches_exact_path() -> None:
    assert is_allowlisted(".claude/commands/my-cmd.md", [".claude/commands/my-cmd.md"])


def test_is_allowlisted_matches_glob() -> None:
    assert is_allowlisted(".opencode/rules/foo.md", [".opencode/rules/*.md"])


def test_is_allowlisted_false_when_no_pattern_matches() -> None:
    assert not is_allowlisted(".claude/agents/developer.md", [".claude/commands/*.md"])


def test_is_allowlisted_false_for_empty_patterns() -> None:
    assert not is_allowlisted(".claude/agents/developer.md", [])


def test_is_drift_detection_enabled_defaults_true_when_key_absent() -> None:
    assert is_drift_detection_enabled({}) is True


def test_is_drift_detection_enabled_false_when_explicitly_disabled() -> None:
    assert is_drift_detection_enabled({"drift-detection": {"enabled": False}}) is False


def test_is_drift_detection_enabled_true_when_explicitly_enabled() -> None:
    assert is_drift_detection_enabled({"drift-detection": {"enabled": True}}) is True


from scripts.lib.generated_file_drift import scan_generated_file_drift


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _managed_index(root: Path, dir_rel: str, *names: str) -> None:
    index_path = root / dir_rel / ".agent-meta-managed"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text("\n".join(names) + "\n", encoding="utf-8")


def _provider_config() -> dict:
    return {"Claude": {
        "agents_dir": ".claude/agents", "skills_dir": ".claude/skills",
        "hooks_dir": ".claude/hooks", "rules_dir": ".claude/rules",
        "commands_dir": ".claude/commands",
        "has_hooks": True, "has_rules": True, "has_commands": True,
    }}


def test_scan_flags_agent_file_whose_content_changed_since_last_hash(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "edited by hand")
    _managed_index(project_root, ".claude/agents", "developer.md")
    from scripts.lib.generated_file_drift import content_hash
    _save_hashes(project_root, {".claude/agents/developer.md": content_hash("original content")}, dry_run=False)

    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, _provider_config())
    paths = [f["path"] for f in findings]
    assert ".claude/agents/developer.md" in paths


def test_scan_does_not_flag_file_with_no_stored_hash_yet(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "brand new")
    _managed_index(project_root, ".claude/agents", "developer.md")

    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, _provider_config())
    assert findings == []


def test_scan_does_not_flag_unchanged_file(tmp_path: Path) -> None:
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "same content")
    _managed_index(project_root, ".claude/agents", "developer.md")
    _save_hashes(project_root, {".claude/agents/developer.md": content_hash("same content")}, dry_run=False)

    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, _provider_config())
    assert findings == []


def test_scan_respects_allowlist(tmp_path: Path) -> None:
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, ".claude/commands/my-cmd.md", "edited by hand")
    _managed_index(project_root, ".claude/commands", "my-cmd.md")
    _save_hashes(project_root, {".claude/commands/my-cmd.md": content_hash("original")}, dry_run=False)
    meta = project_root / ".meta-config"
    meta.mkdir(parents=True, exist_ok=True)
    (meta / "drift-allowlist.yaml").write_text(
        "allow-edits:\n  - .claude/commands/*.md\n", encoding="utf-8",
    )

    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, _provider_config())
    assert findings == []


def test_scan_covers_rules_dir_hooks_dir_and_pipeline_details(tmp_path: Path) -> None:
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, ".claude/rules/branch-guard.md", "edited")
    _managed_index(project_root, ".claude/rules", "branch-guard.md")
    _write(project_root, ".claude/hooks/dod-push-check.sh", "edited")
    _managed_index(project_root, ".claude/hooks", "dod-push-check.sh")
    _write(project_root, ".claude/pipeline-details/bugfix.md", "edited")
    _managed_index(project_root, ".claude/pipeline-details", "bugfix.md")
    _save_hashes(project_root, {
        ".claude/rules/branch-guard.md": content_hash("orig"),
        ".claude/hooks/dod-push-check.sh": content_hash("orig"),
        ".claude/pipeline-details/bugfix.md": content_hash("orig"),
    }, dry_run=False)

    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, _provider_config())
    paths = {f["path"] for f in findings}
    assert paths == {
        ".claude/rules/branch-guard.md",
        ".claude/hooks/dod-push-check.sh",
        ".claude/pipeline-details/bugfix.md",
    }


def test_scan_covers_nested_managed_subdirs(tmp_path: Path) -> None:
    """hooks/lib/ and hooks/release-gates/ carry their OWN .agent-meta-managed
    index (issue #558) -- must be recursed into, not just the top-level hooks/."""
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, ".claude/hooks/lib/hook_common.sh", "edited")
    _managed_index(project_root, ".claude/hooks/lib", "hook_common.sh")
    _managed_index(project_root, ".claude/hooks")  # empty top-level index
    _save_hashes(project_root, {".claude/hooks/lib/hook_common.sh": content_hash("orig")}, dry_run=False)

    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, _provider_config())
    paths = {f["path"] for f in findings}
    assert ".claude/hooks/lib/hook_common.sh" in paths


def test_scan_covers_skill_subdirectory_files(tmp_path: Path) -> None:
    """The skills_dir .agent-meta-managed index lists DIRECTORY names, not
    file names (e.g. "a2a-delegation-gates", a subdir containing SKILL.md)
    -- unlike every other managed dir, whose index lists file names
    directly. Must still be picked up and hashed/compared."""
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, ".claude/skills/a2a-delegation-gates/SKILL.md", "edited by hand")
    _managed_index(project_root, ".claude/skills", "a2a-delegation-gates")
    _save_hashes(project_root, {
        ".claude/skills/a2a-delegation-gates/SKILL.md": content_hash("original content"),
    }, dry_run=False)

    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, _provider_config())
    paths = {f["path"] for f in findings}
    assert ".claude/skills/a2a-delegation-gates/SKILL.md" in paths


def test_scan_unions_rules_sidecar_indexes(tmp_path: Path) -> None:
    """rules/ has THREE index files (.agent-meta-managed, -mcp, -tools) for
    three different writers -- all three contribute managed filenames."""
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, ".claude/rules/mcp-honcho.md", "edited")
    (project_root / ".claude" / "rules").mkdir(parents=True, exist_ok=True)
    (project_root / ".claude" / "rules" / ".agent-meta-managed").write_text("", encoding="utf-8")
    (project_root / ".claude" / "rules" / ".agent-meta-managed-mcp").write_text("mcp-honcho.md\n", encoding="utf-8")
    _save_hashes(project_root, {".claude/rules/mcp-honcho.md": content_hash("orig")}, dry_run=False)

    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, _provider_config())
    paths = {f["path"] for f in findings}
    assert ".claude/rules/mcp-honcho.md" in paths


def test_scan_only_covers_active_providers(tmp_path: Path) -> None:
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, ".gemini/agents/developer.md", "edited")
    _managed_index(project_root, ".gemini/agents", "developer.md")
    _save_hashes(project_root, {".gemini/agents/developer.md": content_hash("orig")}, dry_run=False)

    provider_config = {
        "Claude": _provider_config()["Claude"],
        "Gemini": {"agents_dir": ".gemini/agents", "skills_dir": ".gemini/skills"},
    }
    # config has no "ai-providers" key -> resolve_providers() defaults to
    # ["Claude"] only (see scripts/lib/providers.py) -- Gemini is not active.
    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, provider_config)
    assert findings == []


def test_scan_covers_context_adapter_in_per_provider_mode(tmp_path: Path) -> None:
    """AC-17: a generated context adapter is tracked for drift."""
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, "CLAUDE.md", "edited by hand")
    _save_hashes(project_root, {"CLAUDE.md": content_hash("original")}, dry_run=False)

    config = {"context_file": {"topology": "per-provider", "core_file": "AGENTS.md"}}
    provider_config = {
        "Claude": {
            **_provider_config()["Claude"],
            "context_adapter": True,
            "context_adapter_file": "CLAUDE.md",
        }
    }

    findings = scan_generated_file_drift(
        tmp_path / "agent-meta", project_root, config, provider_config
    )
    assert [f["path"] for f in findings] == ["CLAUDE.md"]


def test_scan_ignores_context_adapter_in_unified_mode(tmp_path: Path) -> None:
    """The default ``unified`` topology never opts adapters into the baseline."""
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, "CLAUDE.md", "edited by hand")
    _save_hashes(project_root, {"CLAUDE.md": content_hash("original")}, dry_run=False)

    config = {"context_file": {"topology": "unified", "core_file": "AGENTS.md"}}
    provider_config = {
        "Claude": {
            **_provider_config()["Claude"],
            "context_adapter": True,
            "context_adapter_file": "CLAUDE.md",
        }
    }

    findings = scan_generated_file_drift(
        tmp_path / "agent-meta", project_root, config, provider_config
    )
    assert findings == []


def _plugin_provider_config(**overrides) -> dict:
    # The provider name is "Claude" only so the default-provider resolver in
    # get_active_providers() finds it; the code under test is purely key-driven
    # (has_plugins / plugin_dir), so the name carries no meaning here.
    pc = dict(_provider_config()["Claude"])
    pc.update({"has_plugins": True, "plugin_dir": ".opencode/plugins"})
    pc.update(overrides)
    return {"Claude": pc}


def test_scan_covers_plugin_dir_when_capability_declared(tmp_path: Path) -> None:
    """AC-20: a generated plugin artifact is drift-tracked via the plugin_dir
    dir_spec (gated on ``has_plugins``)."""
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, ".opencode/plugins/agent-meta-runtime-gate.js", "edited by hand")
    _managed_index(project_root, ".opencode/plugins", "agent-meta-runtime-gate.js")
    _save_hashes(project_root, {
        ".opencode/plugins/agent-meta-runtime-gate.js": content_hash("original"),
    }, dry_run=False)

    findings = scan_generated_file_drift(
        tmp_path / "agent-meta", project_root, {}, _plugin_provider_config()
    )
    assert [f["path"] for f in findings] == [
        ".opencode/plugins/agent-meta-runtime-gate.js"
    ]


def test_scan_ignores_plugin_dir_without_capability(tmp_path: Path) -> None:
    """AC-20/AC-16: without ``has_plugins`` the plugin dir never enters the
    drift baseline, so a stray file there is not reported."""
    from scripts.lib.generated_file_drift import content_hash
    project_root = tmp_path / "project"
    _write(project_root, ".opencode/plugins/agent-meta-runtime-gate.js", "edited by hand")
    _managed_index(project_root, ".opencode/plugins", "agent-meta-runtime-gate.js")
    _save_hashes(project_root, {
        ".opencode/plugins/agent-meta-runtime-gate.js": content_hash("original"),
    }, dry_run=False)

    findings = scan_generated_file_drift(
        tmp_path / "agent-meta", project_root, {},
        _plugin_provider_config(has_plugins=False),
    )
    assert findings == []


from scripts.lib.generated_file_drift import capture_generated_file_hashes, content_hash


def test_capture_writes_hash_for_every_managed_file(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "fresh content")
    _managed_index(project_root, ".claude/agents", "developer.md")

    capture_generated_file_hashes(tmp_path / "agent-meta", project_root, {}, _provider_config(), dry_run=False)

    assert _load_hashes(project_root) == {
        ".claude/agents/developer.md": content_hash("fresh content"),
    }


def test_capture_skips_sync_backup_siblings(tmp_path: Path) -> None:
    """`.sync-backup-<ts>` siblings must never enter the tracked hash baseline.

    They are ephemeral safety copies listed alongside generated files in a
    managed dir. Pinning them in the baseline would make the next sync report
    their (correct) removal as drift forever.
    """
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "fresh content")
    _write(
        project_root,
        ".claude/agents/developer.md.sync-backup-20260912-170235",
        "old content",
    )
    _managed_index(
        project_root,
        ".claude/agents",
        "developer.md",
        "developer.md.sync-backup-20260912-170235",
    )

    capture_generated_file_hashes(tmp_path / "agent-meta", project_root, {}, _provider_config(), dry_run=False)

    hashes = _load_hashes(project_root)
    assert ".claude/agents/developer.md" in hashes
    assert not any(".sync-backup-" in rel for rel in hashes)


def test_capture_skips_sync_backup_inside_managed_skill_dir(tmp_path: Path) -> None:
    """The skills dir index lists directory names; its rglob must skip backups."""
    project_root = tmp_path / "project"
    _write(project_root, ".claude/skills/a2a-delegation-gates/SKILL.md", "fresh content")
    _write(
        project_root,
        ".claude/skills/a2a-delegation-gates/SKILL.md.sync-backup-20260912-170235",
        "old content",
    )
    _managed_index(project_root, ".claude/skills", "a2a-delegation-gates")

    capture_generated_file_hashes(tmp_path / "agent-meta", project_root, {}, _provider_config(), dry_run=False)

    hashes = _load_hashes(project_root)
    assert ".claude/skills/a2a-delegation-gates/SKILL.md" in hashes
    assert not any(".sync-backup-" in rel for rel in hashes)


def test_capture_is_noop_in_dry_run(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "fresh content")
    _managed_index(project_root, ".claude/agents", "developer.md")

    capture_generated_file_hashes(tmp_path / "agent-meta", project_root, {}, _provider_config(), dry_run=True)

    assert _load_hashes(project_root) == {}


def test_capture_then_scan_round_trip_finds_no_drift(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "content v1")
    _managed_index(project_root, ".claude/agents", "developer.md")

    capture_generated_file_hashes(tmp_path / "agent-meta", project_root, {}, _provider_config(), dry_run=False)
    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, _provider_config())

    assert findings == []


def test_capture_overwrites_stale_hash_for_regenerated_content(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "content v1")
    _managed_index(project_root, ".claude/agents", "developer.md")
    _save_hashes(project_root, {".claude/agents/developer.md": content_hash("stale")}, dry_run=False)

    capture_generated_file_hashes(tmp_path / "agent-meta", project_root, {}, _provider_config(), dry_run=False)

    assert _load_hashes(project_root) == {
        ".claude/agents/developer.md": content_hash("content v1"),
    }


from scripts.lib.generated_file_drift import backup_drifted_files


def _backup_siblings(project_root: Path, rel: str) -> list[Path]:
    path = project_root / rel
    return sorted(path.parent.glob(f"{path.name}.sync-backup-*"))


def test_backup_writes_sibling_with_drifted_content(tmp_path: Path) -> None:
    """Issue #734: a drifted file gets a `.sync-backup-<ts>` sibling holding
    exactly the pre-overwrite content."""
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "edited by hand")
    findings = [{"path": ".claude/agents/developer.md", "provider": "Claude"}]

    backups = backup_drifted_files(findings, project_root, SyncLog(), dry_run=False)

    assert len(backups) == 1
    assert backups[0].startswith(".claude/agents/developer.md.sync-backup-")
    siblings = _backup_siblings(project_root, ".claude/agents/developer.md")
    assert len(siblings) == 1
    assert siblings[0].read_text(encoding="utf-8") == "edited by hand"


def test_backup_uses_one_timestamp_across_all_findings(tmp_path: Path) -> None:
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/a.md", "A")
    _write(project_root, ".claude/agents/b.md", "B")
    findings = [
        {"path": ".claude/agents/a.md", "provider": "Claude"},
        {"path": ".claude/agents/b.md", "provider": "Claude"},
    ]

    backups = backup_drifted_files(findings, project_root, SyncLog(), dry_run=False)

    timestamps = {name.rsplit(".sync-backup-", 1)[1] for name in backups}
    assert len(timestamps) == 1
    assert len(backups) == 2


def test_backup_writes_nothing_without_findings(tmp_path: Path) -> None:
    """No drift -> the scan yields no findings -> no backup sibling."""
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "unchanged")
    _managed_index(project_root, ".claude/agents", "developer.md")
    from scripts.lib.generated_file_drift import content_hash
    _save_hashes(project_root, {
        ".claude/agents/developer.md": content_hash("unchanged"),
    }, dry_run=False)

    findings = scan_generated_file_drift(tmp_path / "agent-meta", project_root, {}, _provider_config())
    assert findings == []
    assert backup_drifted_files(findings, project_root, SyncLog(), dry_run=False) == []
    assert list(project_root.rglob("*.sync-backup-*")) == []


def test_backup_writes_nothing_in_dry_run(tmp_path: Path) -> None:
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/developer.md", "edited by hand")
    findings = [{"path": ".claude/agents/developer.md", "provider": "Claude"}]

    backups = backup_drifted_files(findings, project_root, SyncLog(), dry_run=True)

    assert list(project_root.rglob("*.sync-backup-*")) == []
    # dry-run still reports where a backup would have been written
    assert backups and backups[0].startswith(".claude/agents/developer.md.sync-backup-")


def test_backup_is_fail_soft_when_target_is_missing(tmp_path: Path) -> None:
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"

    backups = backup_drifted_files(
        [{"path": ".claude/agents/gone.md", "provider": "Claude"}],
        project_root, SyncLog(), dry_run=False,
    )

    assert backups == []


from scripts.lib.generated_file_drift import resolve_drift_findings


def _finding(rel: str, pre_text: str) -> dict:
    return {"path": rel, "provider": "Claude", "pre_text": pre_text}


def test_scan_findings_carry_pre_text(tmp_path: Path, monkeypatch) -> None:
    """Issue #1081: the scan must capture the pre-write content, because the
    writers overwrite the file before the drift decision is made."""
    from scripts.lib import generated_file_drift as gfd

    project_root = tmp_path / "project"
    target = project_root / ".claude/agents/a.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("edited", encoding="utf-8")
    gfd._save_hashes(project_root, {".claude/agents/a.md": gfd.content_hash("orig")}, dry_run=False)
    monkeypatch.setattr(gfd, "_iter_managed_files", lambda *a, **k: [target])
    monkeypatch.setattr(gfd, "get_active_providers", lambda c, p: ["Claude"])

    assert gfd.scan_generated_file_drift(project_root / "am", project_root, {}, {"Claude": {}}) == [
        {"path": ".claude/agents/a.md", "provider": "Claude", "pre_text": "edited"}
    ]


def test_stale_baseline_no_warning_no_backup(tmp_path: Path) -> None:
    """A baseline that merely lagged behind the generated content is not a
    manual edit: no backup, no warning -- just a stale-baseline note."""
    from scripts.lib.log import SyncLog

    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/a.md", "fresh")
    log = SyncLog()

    real = resolve_drift_findings([_finding(".claude/agents/a.md", "fresh")], project_root, log, dry_run=False)

    assert real == []
    assert list(project_root.rglob("*.sync-backup-*")) == []
    assert log.warnings == []
    assert any("stale hash baseline" in info for info in log.infos)


def test_unchanged_and_writer_handled_is_stale_baseline(tmp_path: Path) -> None:
    """Advisory #1123: unchanged content is only stale when a writer actually
    handled the path in this run (write_checked evaluated it, even if it
    skipped the write because the generated content was already on disk)."""
    from scripts.lib.log import SyncLog

    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/a.md", "fresh")
    log = SyncLog()

    real = resolve_drift_findings(
        [_finding(".claude/agents/a.md", "fresh")], project_root, log, dry_run=False,
        written_paths={".claude/agents/a.md"},
    )

    assert real == []
    assert list(project_root.rglob("*.sync-backup-*")) == []
    assert log.warnings == []


def test_unchanged_but_unwritten_stays_a_real_edit(tmp_path: Path) -> None:
    """Advisory #1123: a managed-index entry no writer handled is a real edit
    even when its content did not change -- warn + backup, never bless it."""
    from scripts.lib.log import SyncLog

    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/orphan.md", "manual edit")
    log = SyncLog()

    real = resolve_drift_findings(
        [_finding(".claude/agents/orphan.md", "manual edit")], project_root,
        log, dry_run=False, written_paths=set(),
    )

    assert [r["path"] for r in real] == [".claude/agents/orphan.md"]
    assert real[0]["overwritten"] is False
    assert log.warnings == []  # warning is emitted by the resolve *stage*
    backups = backup_drifted_files(real, project_root, log, dry_run=False)
    assert len(backups) == 1
    assert (project_root / backups[0]).read_text(encoding="utf-8") == "manual edit"



def test_real_edit_backed_up_from_pre_text(tmp_path: Path) -> None:
    """R3: the writer already overwrote the manual edit, so the backup must
    come from the content captured by the scan, not from the disk."""
    from scripts.lib.log import SyncLog

    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/a.md", "generated v2")
    log = SyncLog()

    real = resolve_drift_findings(
        [_finding(".claude/agents/a.md", "user edit")], project_root, log, dry_run=False,
    )

    assert [r["path"] for r in real] == [".claude/agents/a.md"]
    backups = backup_drifted_files(real, project_root, log, dry_run=False)
    assert len(backups) == 1
    assert (project_root / backups[0]).read_text(encoding="utf-8") == "user edit"


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    """R3: --dry-run reports the pending findings/backups but writes nothing."""
    from scripts.lib.log import SyncLog

    project_root = tmp_path / "project"
    _write(project_root, ".claude/agents/a.md", "user edit")
    log = SyncLog()
    findings = [_finding(".claude/agents/a.md", "user edit")]

    assert resolve_drift_findings(findings, project_root, log, dry_run=True) == findings
    assert len(backup_drifted_files(findings, project_root, log, dry_run=True)) == 1
    assert list(project_root.rglob("*.sync-backup-*")) == []


def test_prune_includes_context_file_dir(tmp_path: Path) -> None:
    """Task 7 (#1161 Pkt 4): backups next to a context file in a subdirectory
    are pruned; a context file outside the managed agent/rules dirs must be
    covered by the prune dir set too.
    """
    import argparse
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from lib.sync_pipeline import _prune_managed_sync_backups  # noqa: E402
    from scripts.lib.log import SyncLog

    project_root = tmp_path / "project"
    context_dir = project_root / "docs"
    context_dir.mkdir(parents=True)
    context_file = context_dir / "CONTEXT.md"
    context_file.write_text("current", encoding="utf-8")
    base = datetime.now().replace(microsecond=0) - timedelta(days=1)
    for index in range(5):
        stamp = (base + timedelta(seconds=index)).strftime("%Y%m%d-%H%M%S")
        (context_dir / f"CONTEXT.md.sync-backup-{stamp}").write_text(
            "old", encoding="utf-8"
        )

    provider_config = {
        "Claude": {"context_file": "docs/CONTEXT.md", "agents_dir": ".claude/agents"}
    }
    _prune_managed_sync_backups(
        project_root, {}, provider_config, argparse.Namespace(dry_run=False), SyncLog()
    )

    remaining = [p for p in context_dir.iterdir() if ".sync-backup-" in p.name]
    assert len(remaining) == 3
    assert context_file.read_text(encoding="utf-8") == "current"


def test_prune_keeps_non_backup_files(tmp_path: Path) -> None:
    """Non-backup files are never candidates, including next to a context file."""
    import argparse
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from lib.sync_pipeline import _prune_managed_sync_backups  # noqa: E402
    from scripts.lib.log import SyncLog

    project_root = tmp_path / "project"
    context_dir = project_root / "docs"
    context_dir.mkdir(parents=True)
    (context_dir / "notes.md").write_text("keep", encoding="utf-8")
    provider_config = {
        "Claude": {"context_file": "docs/CONTEXT.md", "agents_dir": ".claude/agents"}
    }
    _prune_managed_sync_backups(
        project_root, {}, provider_config, argparse.Namespace(dry_run=False), SyncLog()
    )
    assert (context_dir / "notes.md").read_text(encoding="utf-8") == "keep"


def test_resolve_treats_unreadable_file_as_real(tmp_path: Path) -> None:
    """Fail-safe: an unreadable file cannot prove the writer overwrote the
    edit, so it stays a real finding instead of being silently dropped."""
    from scripts.lib.log import SyncLog

    project_root = tmp_path / "project"

    real = resolve_drift_findings(
        [_finding(".claude/agents/gone.md", "user edit")], project_root, SyncLog(), dry_run=False,
    )

    assert [r["path"] for r in real] == [".claude/agents/gone.md"]


from datetime import datetime, timedelta

from scripts.lib.generated_file_drift import prune_sync_backups


def _stamp(days_ago: int) -> str:
    return (datetime.now() - timedelta(days=days_ago)).strftime("%Y%m%d-%H%M%S")


def _write_backup(project_root: Path, rel: str, stamp: str) -> Path:
    path = project_root / f"{rel}.sync-backup-{stamp}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("old content", encoding="utf-8")
    return path


def _backup_count(target_dir: Path) -> int:
    return len([p for p in target_dir.iterdir() if p.is_file() and ".sync-backup-" in p.name])


def test_prune_noop_in_dry_run(tmp_path: Path) -> None:
    """AC-09: in dry_run nothing is pruned and no filesystem mutation occurs."""
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "agents"
    for days in (100, 90, 80, 70, 60, 50):
        _write_backup(project_root, ".claude/agents/a.md", _stamp(days))

    pruned = prune_sync_backups(
        target_dir, project_root, SyncLog(), dry_run=True,
        max_age_days=30, max_per_source=3,
    )

    assert pruned == []
    assert _backup_count(target_dir) == 6


def test_prune_never_deletes_newest_backup(tmp_path: Path) -> None:
    """AC-09: the most recent backup of a source is never pruned."""
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "agents"
    for days in (100, 90, 80, 70, 60, 50):
        _write_backup(project_root, ".claude/agents/a.md", _stamp(days))
    newest = _write_backup(project_root, ".claude/agents/a.md", _stamp(0))

    pruned = prune_sync_backups(
        target_dir, project_root, SyncLog(), dry_run=False,
        max_age_days=30, max_per_source=3,
    )

    assert newest.exists()
    assert newest.name not in {Path(p).name for p in pruned}
    assert pruned  # older, over-threshold backups are still pruned


def test_prune_keeps_three_newest_regardless_of_age(tmp_path: Path) -> None:
    """Issue #1081: retention is count-only -- the 3 newest backups per
    source survive even when they are all younger than max_age_days."""
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "agents"
    target_dir.mkdir(parents=True, exist_ok=True)
    base = datetime.now().replace(microsecond=0) - timedelta(days=1)
    names = [
        f"a.md.sync-backup-{(base + timedelta(seconds=i)).strftime('%Y%m%d-%H%M%S')}"
        for i in range(10)
    ]
    for name in names:
        (target_dir / name).write_text("x", encoding="utf-8")

    pruned = prune_sync_backups(
        target_dir, project_root, SyncLog(), dry_run=False,
        max_age_days=30, max_per_source=3,
    )

    left = sorted(p.name for p in target_dir.iterdir())
    assert left == names[7:]
    assert {Path(p).name for p in pruned} == set(names[:7])


def test_prune_single_old_backup_pruned_by_age(tmp_path: Path) -> None:
    """Issue #1270 (E-09): a lone backup older than max_age_days is pruned;
    a younger lone backup survives."""
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "agents"
    target_dir.mkdir(parents=True, exist_ok=True)
    old = f"a.md.sync-backup-{_stamp(31)}"
    young = f"b.md.sync-backup-{_stamp(29)}"
    for name in (old, young):
        (target_dir / name).write_text("x", encoding="utf-8")

    pruned = prune_sync_backups(
        target_dir, project_root, SyncLog(), dry_run=False,
        max_age_days=30, max_per_source=3,
    )

    assert [Path(p).name for p in pruned] == [old]
    assert [p.name for p in target_dir.iterdir()] == [young]


def test_prune_ignores_non_backup_names(tmp_path: Path) -> None:
    """AC-09: no name other than `*.sync-backup-*` is ever a candidate."""
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "agents"
    _write(project_root, ".claude/agents/a.md", "generated")
    _write(project_root, ".claude/agents/notes.txt", "notes")
    _write(project_root, ".claude/agents/config.yaml", "key: value")

    pruned = prune_sync_backups(
        target_dir, project_root, SyncLog(), dry_run=False,
        max_age_days=30, max_per_source=3,
    )

    assert pruned == []
    assert (target_dir / "a.md").exists()
    assert (target_dir / "notes.txt").exists()
    assert (target_dir / "config.yaml").exists()


def test_prune_skips_unparsable_timestamp(tmp_path: Path) -> None:
    """AC-09: a `*.sync-backup-*` name with an unparsable timestamp is never pruned."""
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "agents"
    # Force the count threshold: the unparsable sibling shares the source with
    # six old, parsable backups.
    for days in (100, 90, 80, 70, 60, 50):
        _write_backup(project_root, ".claude/agents/a.md", _stamp(days))
    unparsable = _write_backup(project_root, ".claude/agents/a.md", "not-a-timestamp")
    orphan = _write_backup(project_root, ".claude/agents/b.md", "garbage")

    pruned = prune_sync_backups(
        target_dir, project_root, SyncLog(), dry_run=False,
        max_age_days=30, max_per_source=3,
    )

    assert unparsable.exists()
    assert orphan.exists()
    assert unparsable.name not in {Path(p).name for p in pruned}
    assert orphan.name not in {Path(p).name for p in pruned}


def test_prune_default_policy_three_and_thirty(tmp_path: Path) -> None:
    """OQ-2/#1081/#1270: backups beyond the 3 newest OR older than 30 days
    are pruned; only a young backup within the 3 newest survives."""
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "agents"
    stamps = {days: _stamp(days) for days in (100, 90, 80, 70, 60, 50, 3, 2, 1)}
    for stamp in stamps.values():
        _write_backup(project_root, ".claude/agents/a.md", stamp)

    pruned = prune_sync_backups(
        target_dir, project_root, SyncLog(), dry_run=False,
        max_age_days=30, max_per_source=3,
    )

    assert {Path(p).name for p in pruned} == {
        f"a.md.sync-backup-{stamps[d]}" for d in (100, 90, 80, 70, 60, 50)
    }
    remaining = {p.name for p in target_dir.iterdir()}
    assert remaining == {f"a.md.sync-backup-{stamps[d]}" for d in (3, 2, 1)}


def test_prune_fail_soft_when_dir_missing(tmp_path: Path) -> None:
    from scripts.lib.log import SyncLog
    project_root = tmp_path / "project"
    project_root.mkdir()

    pruned = prune_sync_backups(
        project_root / ".claude" / "agents", project_root, SyncLog(), dry_run=False,
        max_age_days=30, max_per_source=3,
    )

    assert pruned == []



# ---------------------------------------------------------------------------
# End-to-end sync.py tests (advisory #1123)
# ---------------------------------------------------------------------------

import json
import subprocess
import sys

from tests.timeouts import SYNC_TIMEOUT

_REPO_ROOT = Path(__file__).resolve().parents[1]

_MINIMAL_PROJECT_YAML = """
agent-meta-version: 0.101.0
ai-providers: [Claude]
roles: [orchestrator, developer, git]
project:
  name: drift-e2e-test
  prefix: det
  short: drift-e2e-test
"""


def _run_sync(project_root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"), *extra],
        cwd=str(project_root), capture_output=True, text=True, timeout=SYNC_TIMEOUT,
    )


def test_e2e_prior_run_wrote_files_but_not_hashes_is_stale_not_an_edit(tmp_path):
    """Issue #1081 / advisory #1123: the motivating stale-baseline scenario.

    A previous run wrote the generated files but did not refresh the hash
    sidecar. The next sync must re-baseline silently -- no manual-edit
    warning and no backup -- because a writer handled (and confirmed) every
    one of those files.
    """
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "project.yaml").write_text(
        _MINIMAL_PROJECT_YAML, encoding="utf-8")

    first = _run_sync(tmp_path)
    assert first.returncode == 0, first.stdout + first.stderr

    hashes_path = tmp_path / ".meta-config" / "generated-file-hashes.json"
    hashes = json.loads(hashes_path.read_text(encoding="utf-8"))
    target = ".claude/agents/developer.md"
    assert target in hashes["hashes"]
    # Simulate the interrupted prior run: files on disk are current, the hash
    # sidecar still carries the pre-write baseline.
    hashes["hashes"][target] = content_hash("the pre-write content")
    hashes_path.write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")

    second = _run_sync(tmp_path)

    assert second.returncode == 0, second.stdout + second.stderr
    assert "was manually edited" not in (second.stdout + second.stderr), (
        "a writer-confirmed unchanged file must not be reported as an edit"
    )
    assert list(tmp_path.rglob("*.sync-backup-*")) == []

    refreshed = json.loads(hashes_path.read_text(encoding="utf-8"))
    assert refreshed["hashes"][target] == content_hash(
        (tmp_path / target).read_text(encoding="utf-8"))


# --- #1742: user originals (`.user-backup-*`) ------------------------------

def test_prune_never_selects_user_backups(tmp_path: Path) -> None:
    """AC-5: neither age nor count limits apply to backups of user originals."""
    from scripts.lib.log import SyncLog

    names = {f"a.md.user-backup-{_stamp(60 + i)}" for i in range(4)}
    for name in names:
        (tmp_path / name).write_text("mine", encoding="utf-8")

    prune_sync_backups(tmp_path, tmp_path, SyncLog(), False,
                       max_age_days=30, max_per_source=1, max_total=1)

    assert {p.name for p in tmp_path.iterdir()} == names


def test_backup_name_predicate_covers_both_suffixes() -> None:
    from scripts.lib.artifact_locations import artifact_file_stats
    from scripts.lib.generated_file_drift import is_backup_name
    from scripts.lib.measure_coverage import is_bookkeeping

    for suffix in ("sync-backup", "user-backup"):
        name = f"a.md.{suffix}-20260101-000000"
        assert is_backup_name(name)
        assert is_bookkeeping(f"x/{name}")
        assert artifact_file_stats([name, "a.md"]) == (1, "a.md")
    assert not is_backup_name("a.md")


def test_user_backups_are_not_captured_in_the_hash_baseline(tmp_path: Path) -> None:
    """Drift: a listed name or a skill subtree must not track user backups."""
    from scripts.lib.generated_file_drift import _iter_managed_files

    skills = tmp_path / "skills"
    skill = skills / "demo"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("x", encoding="utf-8")
    (skill / "SKILL.md.user-backup-20260101-000000").write_text("x", encoding="utf-8")
    (skills / ".agent-meta-managed").write_text("demo\n", encoding="utf-8")

    assert [p.name for p in _iter_managed_files(tmp_path, tmp_path, "synthetic", {"skills_dir": "skills"})] == ["SKILL.md"]
