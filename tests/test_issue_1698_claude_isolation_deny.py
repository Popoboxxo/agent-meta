"""Issue #1698: Claude isolation deny entries must use ``Tool(specifier)``.

Claude Code matches a bare glob (``.opencode/**``, ``**/AGENTS.md``) against
TOOL NAMES, so it matches nothing. Fixed by:

* hard dirs -> ``Read(<glob>)`` + ``Edit(<glob>)``;
* analysis-exception dirs -> ``Edit(<glob>)`` only;
* private paths -> ``Read(<glob>)`` + ``Edit(<glob>)``;
* dropping ``Write(<glob>)`` (accepted by Claude but never matched; Edit covers writes);
* migrating old bare globs/Write forms by removing them through the managed
  state;
* validating every managed deny entry against the Claude rule grammar
  (``Tool``/``Tool(specifier)``, including ``mcp__<server>__<tool>`` names
  with hyphens and dotted tool names).

Run: python3 -m pytest tests/test_issue_1698_claude_isolation_deny.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from lib import isolation  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_CLAUDE = {
    "isolation-dirs": [".claude/", "CLAUDE.md"],
    "isolation-private-paths": [
        ".claude/agent-memory/",
        ".claude/agent-memory-local/",
        ".claude/settings.local.json",
        ".claude/agent-meta-state.json",
    ],
    "isolation-mechanism": "claude-settings-deny",
    "settings_file": ".claude/settings.json",
}


def _opencode(extra_private: bool = True) -> dict:
    entry = {
        "isolation-dirs": [".opencode/", "opencode.json", "AGENTS.md"],
        "isolation-mechanism": "opencode-permissions",
    }
    if extra_private:
        entry["isolation-private-paths"] = [
            ".opencode/agent-meta-state.json",
            ".opencode/settings.local.json",
        ]
    return entry


def _registry() -> dict:
    return {"Claude": _CLAUDE, "Opencode": _opencode()}


def _deny(path: Path) -> list[str]:
    return json.loads(path.read_text(encoding="utf-8"))["permissions"]["deny"]


def _state(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_claude_hard_dirs_emit_read_and_edit_no_bare_no_write(tmp_path: Path):
    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], _registry(), SyncLog(), False,
    )
    deny = _deny(tmp_path / ".claude" / "settings.json")
    for glob in (".opencode/**", "**/opencode.json", "**/AGENTS.md"):
        assert f"Read({glob})" in deny
        assert f"Edit({glob})" in deny
        assert glob not in deny, "bare globs match tool names and nothing else"
    assert not any(entry.startswith("Write(") for entry in deny)


def test_claude_exception_and_private_path_forms(tmp_path: Path):
    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], _registry(), SyncLog(), False,
        exceptions={"opencode-expert": [".opencode/"]},
    )
    deny = _deny(tmp_path / ".claude" / "settings.json")
    # Analysis exception: Edit only (read stays allowed, Write is gone).
    assert "Edit(.opencode/**)" in deny
    assert "Read(.opencode/**)" not in deny
    assert "Write(.opencode/**)" not in deny
    # Hard files outside the exception: Read + Edit.
    for glob in ("**/opencode.json", "**/AGENTS.md"):
        assert f"Read({glob})" in deny
        assert f"Edit({glob})" in deny
    # Private paths below the exception: Read + Edit, never Write.
    for private in (".opencode/agent-meta-state.json", ".opencode/settings.local.json"):
        glob = f"**/{private}"
        assert f"Read({glob})" in deny
        assert f"Edit({glob})" in deny
        assert f"Write({glob})" not in deny


def test_old_bare_and_write_entries_are_migrated_through_state(tmp_path: Path):
    settings = tmp_path / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True)
    old_managed = [
        "Edit(.opencode/**)",
        "Write(.opencode/**)",
        "**/opencode.json",
        "**/AGENTS.md",
        "Read(**/.opencode/agent-meta-state.json)",
        "Edit(**/.opencode/agent-meta-state.json)",
        "Write(**/.opencode/agent-meta-state.json)",
        "Read(**/.opencode/settings.local.json)",
        "Edit(**/.opencode/settings.local.json)",
        "Write(**/.opencode/settings.local.json)",
    ]
    user_rule = "Bash(rm -rf:*)"
    settings.write_text(
        json.dumps({"permissions": {"deny": old_managed + [user_rule]}}),
        encoding="utf-8",
    )
    state_path = tmp_path / ".claude" / "agent-meta-state.json"
    state_path.write_text(
        json.dumps({"_agent-meta": "agent-meta managed — do not edit manually",
                    "isolation-deny": old_managed,
                    "mcp-deny": ["mcp__srv__tool"]}),
        encoding="utf-8",
    )

    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], _registry(), SyncLog(), False,
        exceptions={"opencode-expert": [".opencode/"]},
    )

    deny = _deny(settings)
    for stale in ("**/opencode.json", "**/AGENTS.md", "Write(.opencode/**)",
                  "Write(**/.opencode/agent-meta-state.json)",
                  "Write(**/.opencode/settings.local.json)"):
        assert stale not in deny, f"stale managed entry must be removed: {stale}"
    assert user_rule in deny, "user-authored deny entries survive"
    for expected in (
        "Edit(.opencode/**)",
        "Read(**/opencode.json)", "Edit(**/opencode.json)",
        "Read(**/AGENTS.md)", "Edit(**/AGENTS.md)",
        "Read(**/.opencode/agent-meta-state.json)",
        "Edit(**/.opencode/agent-meta-state.json)",
    ):
        assert expected in deny, expected
    assert not any(entry.startswith("Write(") for entry in deny)

    state = _state(state_path)
    assert state["mcp-deny"] == ["mcp__srv__tool"], "sibling namespace survives"
    assert state["isolation-deny"] == [
        entry for entry in deny if entry != user_rule
    ]
    assert all(
        isolation.validate_claude_deny_entries([entry]) == []
        for entry in state["isolation-deny"]
    )


def test_validate_claude_deny_entries_grammar():
    valid = [
        "Read(.opencode/**)",
        "Edit(**/opencode.json)",
        "Bash(rm -rf:*)",
        "mcp__playwright__browser_evaluate",
        "mcp__home-assistant__HassBroadcast",
        "mcp__alpha__admin.restore",
        "Read",
    ]
    assert isolation.validate_claude_deny_entries(valid) == []
    invalid = [".opencode/**", "**/AGENTS.md", ".claude/**", ""]
    assert isolation.validate_claude_deny_entries(invalid) == invalid
    assert isolation.validate_claude_deny_entries("not-a-list") == []


def test_validate_managed_claude_deny_reports_bare_glob_state(tmp_path: Path):
    settings = tmp_path / ".claude" / "settings.json"
    state_path = tmp_path / ".claude" / "agent-meta-state.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps({"permissions": {"deny": [".opencode/**"]}}) + "\n",
                        encoding="utf-8")
    state_path.write_text(
        json.dumps({"isolation-deny": [".opencode/**"]}) + "\n", encoding="utf-8"
    )
    registry = _registry()
    messages = isolation.validate_managed_claude_deny(tmp_path, "Claude", registry)
    assert messages and "'.opencode/**'" in messages[0], messages

    # Valid managed state is clean, including mcp-deny rules whose server/tool
    # names carry hyphens or dots (e.g. home-assistant, admin.restore).
    mcp_rules = [
        "mcp__home-assistant__HassBroadcast",
        "mcp__alpha__admin.restore",
    ]
    settings.write_text(
        json.dumps({"permissions": {"deny": [
            "Read(.opencode/**)", "Edit(.opencode/**)", *mcp_rules,
        ]}}) + "\n",
        encoding="utf-8",
    )
    state_path.write_text(
        json.dumps({"isolation-deny": ["Read(.opencode/**)", "Edit(.opencode/**)"]}) + "\n",
        encoding="utf-8",
    )
    assert isolation.validate_managed_claude_deny(tmp_path, "Claude", registry) == []
    # Non-Claude-mechanism provider is skipped.
    assert isolation.validate_managed_claude_deny(tmp_path, "Opencode", registry) == []


def test_validate_managed_claude_deny_checks_actual_settings_deny(tmp_path: Path):
    """#1698 AC: actual generated settings.json entries are validated too."""
    settings = tmp_path / ".claude" / "settings.json"
    state_path = tmp_path / ".claude" / "agent-meta-state.json"
    settings.parent.mkdir(parents=True)
    # State is clean, but the actual settings document still has a bare glob.
    settings.write_text(
        json.dumps({"permissions": {"deny": [
            "Read(.opencode/**)", "Edit(.opencode/**)", ".opencode/**",
        ]}}) + "\n",
        encoding="utf-8",
    )
    state_path.write_text(
        json.dumps({"isolation-deny": ["Read(.opencode/**)", "Edit(.opencode/**)"]}) + "\n",
        encoding="utf-8",
    )
    messages = isolation.validate_managed_claude_deny(tmp_path, "Claude", _registry())
    assert messages and "'.opencode/**'" in messages[0], messages

    # Absent state file must not hide an invalid entry in actual settings.
    state_path.unlink()
    messages = isolation.validate_managed_claude_deny(tmp_path, "Claude", _registry())
    assert messages and "'.opencode/**'" in messages[0], messages


def test_validate_cli_reports_invalid_managed_claude_deny(tmp_path: Path):
    """#1698: --validate integration surfaces an invalid managed deny entry."""
    import os
    import shutil
    import subprocess

    repo_root = Path(__file__).resolve().parent.parent
    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir()
    shutil.copyfile(
        repo_root / "tests" / "scenarios" / "configs" / "01-minimal-claude.project.yaml",
        config_dir / "project.yaml",
    )
    settings_dir = tmp_path / ".claude"
    settings_dir.mkdir()
    (settings_dir / "settings.json").write_text(
        json.dumps({"permissions": {"deny": [".opencode/**"]}}) + "\n",
        encoding="utf-8",
    )
    (settings_dir / "agent-meta-state.json").write_text(
        json.dumps({"isolation-deny": [".opencode/**"]}) + "\n",
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["TMPDIR"] = str(tmp_path / "tmp")
    (tmp_path / "tmp").mkdir()
    result = subprocess.run(
        [sys.executable, str(repo_root / "scripts" / "sync.py"),
         "--validate-config-only"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=180,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "provider-isolation.invalid-deny" in output, output
    assert "'.opencode/**'" in output, output
