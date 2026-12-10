"""Unit tests for lib.consistency.hook_drift.check_stale_deployed_hooks (#630, #650).

Covers the version-drift comparison between a project's deployed hook copy
(``.claude/hooks/<name>.sh``) and the current ``hooks/1-generic/`` source:
version match, version mismatch (WARNING), missing deployed file, and a
missing ``.agent-meta-managed`` index (nothing to compare against).
"""
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.hook_drift import (
    _registered_hook_stems,
    check_hook_enablement_consistency,
    check_stale_deployed_hooks,
)
from lib.consistency.report import Severity
from lib.hooks import _gemini_cli_adapter_command
from lib.providers import GEMINI_CLI_HOOK_PROTOCOL

_HOOK_SOURCE = """\
#!/bin/bash
# hook: my-hook
# version: {version}
# event: PreToolUse
exit 0
"""


def _write_source(agent_meta_root: Path, name: str, version: str) -> None:
    d = agent_meta_root / "hooks" / "1-generic"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(_HOOK_SOURCE.format(version=version), encoding="utf-8")


def _write_deployed(project_root: Path, name: str, version: str, managed: list[str]) -> Path:
    d = project_root / ".claude" / "hooks"
    d.mkdir(parents=True, exist_ok=True)
    deployed = d / name
    deployed.write_text(_HOOK_SOURCE.format(version=version), encoding="utf-8")
    (d / ".agent-meta-managed").write_text("\n".join(managed) + "\n", encoding="utf-8")
    return deployed


_PROVIDER_CONFIG = {"claude": {"hooks_dir": ".claude/hooks"}}
_CONFIG = {"platforms": []}


def test_no_findings_when_deployed_version_matches_source(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-hook.sh", "2.0.0")
    _write_deployed(project_root, "my-hook.sh", "2.0.0", ["my-hook.sh"])

    findings = check_stale_deployed_hooks(project_root, agent_meta_root, _CONFIG, _PROVIDER_CONFIG)

    assert findings == []


def test_warning_when_deployed_version_is_stale(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-hook.sh", "2.0.0")
    _write_deployed(project_root, "my-hook.sh", "1.0.0", ["my-hook.sh"])

    findings = check_stale_deployed_hooks(project_root, agent_meta_root, _CONFIG, _PROVIDER_CONFIG)

    assert len(findings) == 1
    finding = findings[0]
    assert finding.severity == Severity.WARNING
    assert finding.check == "hooks.stale-deployed-version"
    assert finding.file == ".claude/hooks/my-hook.sh"
    assert "1.0.0" in finding.message
    assert "2.0.0" in finding.message


def test_no_findings_when_deployed_file_is_missing(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-hook.sh", "2.0.0")
    # Managed index references a hook that was deleted/never deployed.
    hooks_dir = project_root / ".claude" / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / ".agent-meta-managed").write_text("my-hook.sh\n", encoding="utf-8")

    findings = check_stale_deployed_hooks(project_root, agent_meta_root, _CONFIG, _PROVIDER_CONFIG)

    assert findings == []


def test_no_findings_when_managed_index_is_absent(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_source(agent_meta_root, "my-hook.sh", "2.0.0")
    hooks_dir = project_root / ".claude" / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / "my-hook.sh").write_text(_HOOK_SOURCE.format(version="1.0.0"), encoding="utf-8")
    # No .agent-meta-managed index -> project-owned hook, must not be judged.

    findings = check_stale_deployed_hooks(project_root, agent_meta_root, _CONFIG, _PROVIDER_CONFIG)

    assert findings == []


def test_no_findings_when_no_hook_sources_exist(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"  # hooks/1-generic never created
    project_root = tmp_path / "project"
    _write_deployed(project_root, "my-hook.sh", "1.0.0", ["my-hook.sh"])

    findings = check_stale_deployed_hooks(project_root, agent_meta_root, _CONFIG, _PROVIDER_CONFIG)

    assert findings == []


_ANTIGRAVITY_PROVIDER_CONFIG = {"Codex": {
    "hooks_dir": ".agents/hooks",
    "hook_protocol": "antigravity-hooks-json",
    "hooks_config_file": ".agents/hooks.json",
}}


def test_registered_hook_stems_ignores_underscore_metadata_keys(tmp_path):
    """A `_`-prefixed top-level key in hooks.json is metadata (hooks.py's
    `_agent-meta` provenance marker), never a hook registration (F5)."""
    project_root = tmp_path / "project"
    cfg_dir = project_root / ".agents"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "hooks.json").write_text(
        "{\n"
        '  "_agent-meta": {"managed": "agent-meta managed — do not edit manually"},\n'
        '  "orchestrator-guard": {"PreToolUse": []}\n'
        "}\n",
        encoding="utf-8",
    )
    pc = {"hook_protocol": "antigravity-hooks-json", "hooks_config_file": ".agents/hooks.json"}

    stems = _registered_hook_stems(project_root, pc, ".agents/hooks")

    assert stems == {"orchestrator-guard"}
    assert "_agent-meta" not in stems


# --- Gemini CLI settings protocol (#1430, IC-7) -----------------------------

_GEMINI_CLI_PROVIDER = {
    "hooks_dir": ".gemini/hooks",
    "settings_file": ".gemini/settings.json",
    "hook_protocol": GEMINI_CLI_HOOK_PROTOCOL,
}


def _write_gemini_settings(project_root: Path, document) -> None:
    d = project_root / ".gemini"
    d.mkdir(parents=True, exist_ok=True)
    text = document if isinstance(document, str) else json.dumps(document)
    (d / "settings.json").write_text(text + "\n", encoding="utf-8")


def test_gemini_cli_settings_branch_reads_event_keyed_hooks(tmp_path):
    """An event-keyed `hooks` block in settings_file yields the registered
    stems; foreign commands and non-hook keys are ignored."""
    project_root = tmp_path / "project"
    _write_gemini_settings(project_root, {
        "mcpServers": {"server": {}},
        "hooks": {
            "BeforeTool": [
                {"matcher": "*", "hooks": [
                    {"type": "command", "command": "bash .gemini/hooks/my-guard.sh"},
                    {"type": "command", "command": "echo foreign"},
                ]},
            ],
            "AfterTool": [
                {"hooks": [{"type": "command",
                            "command": 'AM_PROJECT_DIR="${P}" bash "${P}"/.gemini/hooks/other.sh'}]},
            ],
        },
    })

    stems = _registered_hook_stems(project_root, _GEMINI_CLI_PROVIDER, ".gemini/hooks")

    assert stems == {"my-guard", "other"}


def test_gemini_cli_settings_branch_reads_the_real_adapter_command(tmp_path):
    """The command the writer actually emits (adapter script + target hook
    argument) is recognized by the drift reader -- writer and reader share one
    format definition."""
    project_root = tmp_path / "project"
    _write_gemini_settings(project_root, {
        "hooks": {"BeforeTool": [{"hooks": [
            {"type": "command",
             "command": _gemini_cli_adapter_command(
                 "orchestrator-guard.sh", ".gemini/hooks", "${GEMINI_PROJECT_DIR}")},
        ]}]},
    })

    stems = _registered_hook_stems(project_root, _GEMINI_CLI_PROVIDER, ".gemini/hooks")

    assert stems == {"orchestrator-guard"}


def test_gemini_cli_settings_branch_requires_settings_file(tmp_path):
    assert _registered_hook_stems(tmp_path, _GEMINI_CLI_PROVIDER, ".gemini/hooks") == set()


def test_gemini_cli_settings_branch_tolerates_malformed_hooks(tmp_path):
    """Malformed settings are the writer's error path (IC-5): no raise here,
    including nested malformed entry shapes and a null hooks block."""
    project_root = tmp_path / "project"
    for document in (
        {"hooks": None},
        {"hooks": []},
        {"hooks": "nope"},
        {"hooks": {"BeforeTool": [{"hooks": None}]}},
        {"hooks": {"BeforeTool": [{"hooks": 3}]}},
        {"hooks": {"BeforeTool": "not-a-list"}},
    ):
        _write_gemini_settings(project_root, document)
        assert _registered_hook_stems(
            project_root, _GEMINI_CLI_PROVIDER, ".gemini/hooks") == set(), document
    _write_gemini_settings(project_root, "{not json")
    assert _registered_hook_stems(project_root, _GEMINI_CLI_PROVIDER, ".gemini/hooks") == set()


def test_unknown_protocol_still_falls_back_to_the_claude_form(tmp_path):
    """Today's behavior is unchanged: only the three known protocols branch."""
    project_root = tmp_path / "project"
    d = project_root / ".claude"
    d.mkdir(parents=True)
    (d / "settings.json").write_text(json.dumps({
        "hooks": {"PreToolUse": [{"hooks": [
            {"type": "command", "command": "bash .claude/hooks/fallback.sh"}]}]},
    }), encoding="utf-8")
    pc = {"hook_protocol": "not-a-protocol", "hooks_dir": ".claude/hooks",
          "settings_file": ".claude/settings.json"}

    assert _registered_hook_stems(project_root, pc, ".claude/hooks") == {"fallback"}


def test_underscore_managed_hook_key_is_not_a_registration(tmp_path):
    """A managed hook whose only hooks.json key is `_`-prefixed (the metadata
    convention) must still be flagged enabled-but-not-registered — a foreign
    `_`-prefixed key must not masquerade as its registration (F5)."""
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    source_dir = agent_meta_root / "hooks" / "1-generic"
    source_dir.mkdir(parents=True)
    (source_dir / "_hidden.sh").write_text(
        "#!/bin/bash\n"
        "# hook: _hidden\n"
        "# version: 2.0.0\n"
        "# event: PreToolUse\n"
        "# enabled_by_default: true\n"
        "exit 0\n",
        encoding="utf-8",
    )
    hooks_dir = project_root / ".agents" / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / ".agent-meta-managed").write_text("_hidden.sh\n", encoding="utf-8")
    (hooks_dir / "_hidden.sh").write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
    (project_root / ".agents" / "hooks.json").write_text(
        "{\n"
        '  "_agent-meta": {"managed": "agent-meta managed — do not edit manually"},\n'
        '  "_hidden": {"PreToolUse": []}\n'
        "}\n",
        encoding="utf-8",
    )

    findings = check_hook_enablement_consistency(
        project_root, agent_meta_root, _CONFIG, _ANTIGRAVITY_PROVIDER_CONFIG)

    assert any(f.check == "hooks.enabled-but-not-registered" for f in findings), findings


def test_sync_time_placeholders_only_appear_on_their_assignment_lines():
    """Issue #1151 F6-12: scripts/lib/hooks.py bakes the hook placeholders with
    a plain str.replace over the whole file. A comment that spelled the braced
    placeholder out (repo-containment-impl.sh) was rewritten to the provider
    name in every rendered copy. Each placeholder may only appear on the
    shell assignment that consumes it."""
    placeholders = {
        "{{AGENT_META_PROVIDER}}": 'AGENT_META_PROVIDER="{{AGENT_META_PROVIDER}}"',
        "{{AGENT_META_HOOK_AGENT_ID}}": 'HOOK_AGENT_ID_RELIABLE="{{AGENT_META_HOOK_AGENT_ID}}"',
        "{{AGENT_META_HOOK_ROLE_FIELD}}": 'HOOK_ROLE_FIELD_RELIABLE="{{AGENT_META_HOOK_ROLE_FIELD}}"',
    }
    offenders = []
    for path in sorted((REPO_ROOT / "hooks").rglob("*.sh")):
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for token, assignment in placeholders.items():
                if token in line and line.strip() != assignment:
                    offenders.append(f"{path.relative_to(REPO_ROOT)}:{lineno}: {line.strip()}")
    assert offenders == []


def test_hooks_carry_no_provider_header() -> None:
    """#1248/#1528: hook headers name a contract, never a provider.

    The header used to be read as a provider filter by parse_hook_metadata.
    `# requires:` replaces it everywhere (1-generic since #1248, the
    0-external graphify guards since #1528); the legacy key stays parseable
    only for hooks of external projects.
    """
    offenders = [
        str(p.relative_to(REPO_ROOT))
        for p in sorted((REPO_ROOT / "hooks").rglob("*.sh"))
        if any(line.startswith("# provider:") for line in p.read_text(encoding="utf-8").splitlines()[:15])
    ]
    assert offenders == []
