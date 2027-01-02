"""Structure, render matrix, guard and documentation tests for the ``/status`` command.

SPEC-status-command (Rev. 7), IC-4/IC-6/IC-8/IC-9,
AC-STATUS-17/18/19/20/23/24/25/28/30/31/32/34.

The command is prompt-only: the deterministic contract is the file itself
(frontmatter, capability gate, exact CLI calls, read-only and provider-neutral
prohibitions) plus the per-provider render matrix over
``sync_commands_for_provider``. The documentation pins cover the howto, the
two-mode CLI reference, the slash-command/guide listings, README, CHANGELOG and
the Q2=A no-template-change contract.
"""
from __future__ import annotations

import ast
import hashlib
import inspect
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import commands as commands_mod  # noqa: E402
from lib import variables as variables_mod  # noqa: E402
from lib.commands import sync_commands_for_provider  # noqa: E402
from lib.consistency import commands as consistency_commands  # noqa: E402
from lib.consistency import placeholders as placeholders_mod  # noqa: E402
from lib.frontmatter import split_frontmatter  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.providers import load_provider_capabilities  # noqa: E402

COMMAND = REPO_ROOT / "commands" / "1-generic" / "status.md"
GENERIC_COMMANDS = REPO_ROOT / "commands" / "1-generic"

EXPECTED_DESCRIPTION = (
    "Show the aggregated agent and task status snapshot (read-only, optional live probe)"
)
EXPECTED_HINT = (
    "[--all | --session <id>] [--format table|list|compact|json] "
    "[--detail summary|normal|full]"
)
EXPECTED_ALLOWED_TOOLS = ["Bash", "Read", "Glob"]

PROBE_PROVIDERS = ("Claude", "Gemini")
ARTEFACT_ONLY_PROVIDERS = ("Opencode", "Continue", "Copilot", "Mammouth", "ZCode")
COMMAND_PROVIDERS = PROBE_PROVIDERS + ARTEFACT_ONLY_PROVIDERS
NO_COMMAND_PROVIDERS = ("Codex", "KimiCode", "Hermes")
PROVIDER_NAMES = COMMAND_PROVIDERS + NO_COMMAND_PROVIDERS

FORBIDDEN_TOOL_LITERALS = (
    "TaskStop",
    "close_agent",
    "send_input",
    "wait_agent",
    "SendMessage",
    "send_message",
)
I2_HINT = "live probe unavailable: no probe tool declared; artefact-only view"


class _AllActive:
    def all_active(self, roles):
        return True

    def has(self, role):
        return True


@pytest.fixture(scope="module")
def text() -> str:
    assert COMMAND.exists(), f"missing command file: {COMMAND}"
    return COMMAND.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def frontmatter(text: str) -> dict:
    block, _body = split_frontmatter(text)
    assert block, "command has no YAML frontmatter"
    data = yaml.safe_load(block.strip().strip("-").strip())
    assert isinstance(data, dict), "frontmatter is not a mapping"
    return data


@pytest.fixture(scope="module")
def body(text: str) -> str:
    _block, body = split_frontmatter(text)
    return body


# ===========================================================================
# Frontmatter / structure
# ===========================================================================


def test_frontmatter_contract(frontmatter: dict) -> None:                     # IC-4
    assert frontmatter.get("description") == EXPECTED_DESCRIPTION
    assert frontmatter.get("allowed-tools") == EXPECTED_ALLOWED_TOOLS
    for forbidden in ("Agent", "Write", "Edit"):
        assert forbidden not in frontmatter["allowed-tools"]
    assert frontmatter.get("argument-hint") == EXPECTED_HINT
    assert frontmatter.get("status_probe") is True


def test_command_is_prompt_only_without_roles(frontmatter: dict, text: str) -> None:
    assert "requires_roles" not in frontmatter
    assert "requires_roles" not in text
    lowered = text.lower()
    assert "dispatch" not in lowered


def test_body_uses_arguments(body: str) -> None:                             # AC-17
    assert "$ARGUMENTS" in body


def test_check_command_frontmatter_clean() -> None:                          # AC-17
    text = COMMAND.read_text(encoding="utf-8")
    findings = consistency_commands.check_command_frontmatter(
        COMMAND, text, REPO_ROOT
    )
    assert findings == [], findings


@pytest.mark.parametrize("value", ['"yes"', "1", "[true]", "maybe"])
def test_check_command_frontmatter_flags_non_bool_status_probe(
    tmp_path: Path, text: str, value: str
) -> None:
    bad = text.replace("status_probe: true", f"status_probe: {value}")
    assert bad != text
    path = tmp_path / "commands" / "1-generic" / "status.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(bad, encoding="utf-8")
    findings = consistency_commands.check_command_frontmatter(path, bad, REPO_ROOT)
    probe = [f for f in findings if f.check == "commands.status-probe-not-bool"]
    assert len(probe) == 1, findings
    assert probe[0].severity.value == "ERROR"


def test_placeholders_are_registered_known(text: str) -> None:
    findings = placeholders_mod.check_placeholders(COMMAND, text, REPO_ROOT)
    assert [f for f in findings if f.check == "placeholders.unknown"] == []


# ===========================================================================
# Body contract: calls, conditional, probe protocol, fail-soft
# ===========================================================================


def test_conditional_gate_uses_existing_engine(body: str) -> None:            # IC-4/8
    assert "{{#if STATUS_PROBE_ENABLED}}" in body
    assert "{{else}}" in body
    assert "{{/if}}" in body
    active = body.split("{{#if STATUS_PROBE_ENABLED}}", 1)[1].split("{{else}}", 1)[0]
    inactive = body.split("{{else}}", 1)[1].split("{{/if}}", 1)[0]
    assert "{{STATUS_PROBE_TOOLS}}" in active
    assert I2_HINT in inactive
    assert I2_HINT not in active


def test_discovery_call_exact_and_json_last(body: str) -> None:               # F6
    expected = (
        "python3 {{AGENT_META_REL_PATH}}scripts/sync.py "
        "--agent-status $ARGUMENTS --format json"
    )
    assert expected in body
    discovery_lines = [
        line for line in body.splitlines()
        if "--agent-status $ARGUMENTS --format json" in line
    ]
    assert discovery_lines
    for line in discovery_lines:
        trailing = line.split("--format json", 1)[1]
        assert trailing.strip("` ").strip() == "", line


def test_merge_calls_apply_user_format_and_detail(body: str) -> None:         # F6
    assert "--status-probe-merge $ARGUMENTS --probe-response -" in body
    assert "--status-probe-merge $ARGUMENTS --probe-state empty" in body
    assert "--status-probe-merge $ARGUMENTS --probe-state unavailable" in body
    merge_lines = [
        line for line in body.splitlines() if "--status-probe-merge" in line
    ]
    assert merge_lines
    for line in merge_lines:
        assert "--format json" not in line
    assert "--format" in body and "--detail" in body


def test_artefact_only_branch_flow(body: str) -> None:                       # IC-4 nr. 7/8
    inactive = body.split("{{else}}", 1)[1].split("{{/if}}", 1)[0]
    assert "--agent-status $ARGUMENTS" in inactive
    assert "--format json" not in inactive
    assert "--status-probe-merge $ARGUMENTS --probe-state unavailable" in inactive
    assert I2_HINT in inactive
    assert "status-query-v1" not in inactive


def test_probe_branch_tools_and_target_selection(body: str) -> None:         # IC-4 nr. 8
    active = body.split("{{#if STATUS_PROBE_ENABLED}}", 1)[1].split("{{else}}", 1)[0]
    assert "{{STATUS_PROBE_TOOLS}}" in active
    assert 'status == "running"' in active
    lowered = active.lower()
    assert "never query terminal" in lowered
    assert "stopped" in lowered
    assert "--status-probe-merge $ARGUMENTS --probe-state empty" in active
    assert "--status-probe-merge $ARGUMENTS --probe-response -" in active


def test_probe_query_protocol_and_fail_soft(body: str) -> None:              # AC-31
    active = body.split("{{#if STATUS_PROBE_ENABLED}}", 1)[1].split("{{else}}", 1)[0]
    assert "status-query-v1" in active
    assert "response_contract" in active
    assert "status-response-v1" in active
    assert "reply_within_seconds" in active
    lowered = active.lower()
    assert "no prose" in lowered
    assert "no code fence" in lowered
    assert "60 seconds" in lowered
    assert "no retry" in lowered
    assert "no polling" in lowered
    assert "no loop" in lowered
    assert "untrusted data" in lowered
    for kind in ('"timeout"', '"unavailable"', '"invalid"'):
        assert kind in active, kind


# ===========================================================================
# Read-only, #1672 limit and neutrality guards
# ===========================================================================


def test_read_only_prohibitions_and_enabled_false(body: str) -> None:        # AC-18
    lowered = body.lower()
    for forbidden in ("git commit", "git push", "git branch"):
        assert forbidden in lowered, forbidden
    assert ".meta-viz/" in body
    assert "never" in lowered or "do not" in lowered
    assert "enabled: false" in body
    assert "read-only" in lowered


def test_optional_read_only_enrichment_reports_gaps(body: str) -> None:      # IC-4 nr. 5
    for cmd in ("git status --porcelain", "git log -1", "gh pr list"):
        assert cmd in body, cmd
    assert "gap" in body.lower()
    assert "read-only" in body.lower()


def test_provider_neutral_control_prohibitions(body: str) -> None:           # AC-32, F9
    lowered = body.lower()
    for action in (
        "stop", "interrupt", "close", "inject input", "wake", "restart",
        "rescue", "reconcile",
    ):
        assert action in lowered, action
    assert "status-query-v1" in body


def test_no_tool_literals_provider_names_paths_or_markers(text: str) -> None:
    for literal in FORBIDDEN_TOOL_LITERALS:
        assert literal not in text, literal
    lowered = text.lower()
    for provider in PROVIDER_NAMES:
        assert provider.lower() not in lowered, provider
    for literal in (".agent-meta/", "docs/specs/", "docs/plans/", ".tmp/"):
        assert literal not in text, literal
    for marker in ("/home/", "C:\\", "C:/", "/Users/", "***"):
        assert marker not in text, marker
    for slug in ("Popoboxxo", "reqogniloom", "sharkord"):
        assert slug.lower() not in lowered, slug


# ===========================================================================
# Render matrix over sync_commands_for_provider
# ===========================================================================


def _provider_configs() -> dict:
    return yaml.safe_load(
        (REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
    )["providers"]


def _capabilities() -> dict:
    return load_provider_capabilities(REPO_ROOT)


def _render_provider(tmp_path: Path, provider: str, variables: dict) -> Path:
    pc_all = _provider_configs()
    project = tmp_path / provider / "project"
    project.mkdir(parents=True, exist_ok=True)
    sync_commands_for_provider(
        REPO_ROOT, project, {}, SyncLog(), False, provider,
        provider_config=pc_all, variables=variables, active_set=_AllActive(),
    )
    pc = pc_all[provider]
    ext = pc.get("commands_ext", ".md")
    return project / pc["commands_dir"] / f"status{ext}"


@pytest.fixture(scope="module")
def rendered(tmp_path_factory) -> dict:
    tmp_path = tmp_path_factory.mktemp("status-render")
    variables = {"AGENT_META_REL_PATH": ".agent-meta/"}
    return {
        provider: _render_provider(tmp_path, provider, variables)
        for provider in COMMAND_PROVIDERS
    }


def test_render_matrix_has_seven_command_providers() -> None:                 # AC-19
    caps = _capabilities()
    command_providers = sorted(
        p for p, c in caps.items() if c.get("commands") is True
    )
    assert command_providers == sorted(COMMAND_PROVIDERS)
    non_command = sorted(p for p, c in caps.items() if c.get("commands") is False)
    assert non_command == sorted(NO_COMMAND_PROVIDERS)


def test_render_matrix_probe_branch(rendered: dict) -> None:                  # AC-30
    caps = _capabilities()
    for provider in PROBE_PROVIDERS:
        out = rendered[provider].read_text(encoding="utf-8")
        assert "status_probe" not in out
        assert "STATUS_PROBE_ENABLED" not in out
        assert "STATUS_PROBE_TOOLS" not in out
        assert "{{#if" not in out
        assert "{{else}}" not in out
        assert "{{/if}}" not in out
        tools = caps[provider]["worker_status_probe_tools"]
        assert tools
        expected_tools = ", ".join(f"`{t}`" for t in tools)
        assert expected_tools in out
        assert I2_HINT not in out
        assert "--probe-state unavailable" not in out
        assert "status-query-v1" in out
        assert "status-response-v1" in out
        args_token = "{{args}}" if provider == "Gemini" else "$ARGUMENTS"
        assert f"--agent-status {args_token} --format json" in out
        assert f"--status-probe-merge {args_token} --probe-response -" in out
        assert f"--status-probe-merge {args_token} --probe-state empty" in out
        if provider == "Claude":
            assert 'allowed-tools: ["Bash", "Read", "Glob", "SendMessage"]' in out
            assert "`SendMessage`" in out
            assert "`send_message`" not in out
            assert "{{" not in out
        else:
            assert "allowed-tools" not in out
            assert "`send_message`" in out
            assert "`SendMessage`" not in out
            assert "{{args}}" in out
            assert 'description = "' in out


def test_render_matrix_artefact_only_branch(rendered: dict) -> None:         # AC-30
    for provider in ARTEFACT_ONLY_PROVIDERS:
        out = rendered[provider].read_text(encoding="utf-8")
        assert "status_probe" not in out
        assert "STATUS_PROBE" not in out
        assert "{{#if" not in out
        assert "{{else}}" not in out
        assert "{{/if}}" not in out
        assert I2_HINT in out
        assert "--status-probe-merge $ARGUMENTS --probe-state unavailable" in out
        assert "--agent-status $ARGUMENTS" in out
        assert "--format json" not in out
        assert "status-query-v1" not in out
        assert "status-response-v1" not in out
        assert "`SendMessage`" not in out
        assert "`send_message`" not in out
        assert 'allowed-tools: ["Bash", "Read", "Glob"]' in out


def test_directive_stripped_in_every_render(rendered: dict) -> None:         # AC-17
    for provider in COMMAND_PROVIDERS:
        out = rendered[provider].read_text(encoding="utf-8")
        assert "status_probe: true" not in out, provider
        assert "status_probe:" not in out, provider
        assert "{{#if" not in out and "{{else}}" not in out, provider


def test_non_command_providers_write_no_status_command(tmp_path: Path) -> None:
    variables = {"AGENT_META_REL_PATH": ".agent-meta/"}
    pc_all = _provider_configs()
    for provider in NO_COMMAND_PROVIDERS:
        project = tmp_path / provider / "project"
        project.mkdir(parents=True)
        sync_commands_for_provider(
            REPO_ROOT, project, {}, SyncLog(), False, provider,
            provider_config=pc_all, variables=variables, active_set=_AllActive(),
        )
        assert list(project.rglob("status.*")) == [], provider


# --- 26 existing commands byte-identical -------------------------------------

_EXISTING_COMMAND_STEMS = sorted(
    p for p in GENERIC_COMMANDS.glob("*.md") if p.name != "status.md"
)


def _legacy_render(source_path: Path, provider: str, pc: dict, stream_log) -> str:
    """The pre-Task-11 render path without the probe overlay/helpers."""
    from lib.config import substitute
    from lib.variables import strip_inactive_conditional_blocks

    source = source_path.read_text(encoding="utf-8")
    content = commands_mod._strip_requires_roles(source)
    content = substitute(
        content, {}, f"commands/1-generic/{source_path.name}", stream_log
    )
    content = strip_inactive_conditional_blocks(content, {}, log=stream_log)
    content = commands_mod._command_transform(pc["commands_format"], provider)(
        content, source_path.stem
    )
    capabilities = load_provider_capabilities(REPO_ROOT).get(provider, {})
    content = commands_mod._apply_command_capability_fields(
        content, source_path.stem, provider, capabilities, {}, stream_log
    )
    return content


def test_existing_26_commands_render_byte_identical(tmp_path: Path) -> None:  # AC-30
    assert len(_EXISTING_COMMAND_STEMS) == 26, len(_EXISTING_COMMAND_STEMS)
    pc_all = _provider_configs()
    for provider in COMMAND_PROVIDERS:
        project = tmp_path / provider / "project"
        project.mkdir(parents=True)
        sync_commands_for_provider(
            REPO_ROOT, project, {}, SyncLog(), False, provider,
            provider_config=pc_all, variables={}, active_set=_AllActive(),
        )
        pc = pc_all[provider]
        out_dir = project / pc["commands_dir"]
        ext = pc.get("commands_ext", ".md")
        for source_path in _EXISTING_COMMAND_STEMS:
            produced = out_dir / f"{source_path.stem}{ext}"
            assert produced.is_file(), (provider, produced)
            expected = _legacy_render(source_path, provider, pc, SyncLog())
            assert produced.read_bytes() == expected.encode("utf-8"), (
                provider, source_path.name
            )


# ===========================================================================
# Infra guards: no control actions / provider dispatch in probe logic
# ===========================================================================


def test_probe_command_logic_has_no_provider_names_or_control_tools() -> None:
    targets = [
        (commands_mod, "command_requests_status_probe"),
        (commands_mod, "_strip_status_probe_directive"),
        (commands_mod, "_declared_status_probe_tools"),
        (commands_mod, "_apply_status_probe_allowed_tools"),
        (variables_mod, "render_status_probe_tools"),
        (variables_mod, "resolve_command_probe_vars"),
    ]
    for module, name in targets:
        source = inspect.getsource(getattr(module, name))
        assert "provider ==" not in source, name
        for provider in PROVIDER_NAMES:
            assert provider not in source, (name, provider)
        for literal in FORBIDDEN_TOOL_LITERALS:
            assert literal not in source, (name, literal)
        for forbidden in ("subprocess", "socket", "urllib", "http.client"):
            assert forbidden not in source, (name, forbidden)


def test_command_infra_files_have_no_control_actions_or_provider_equality() -> None:
    forbidden_call_names = {
        "TaskStop", "send_input", "close_agent", "wait_agent",
        "SendMessage", "send_message", "Popen", "urlopen",
    }
    for module in (commands_mod, variables_mod):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "provider ==" not in source, module.__name__
        for literal in FORBIDDEN_TOOL_LITERALS:
            assert literal not in source, (module.__name__, literal)
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                name = (
                    func.id if isinstance(func, ast.Name)
                    else func.attr if isinstance(func, ast.Attribute)
                    else ""
                )
                assert name not in forbidden_call_names, (module.__name__, name)
                assert name not in {"Popen", "run", "check_output"}, (
                    module.__name__, name
                )


def test_command_source_body_has_no_probe_tools_or_control_names(body: str) -> None:
    for literal in FORBIDDEN_TOOL_LITERALS:
        assert literal not in body, literal
    assert "dispatch" not in body.lower()
    for provider in PROVIDER_NAMES:
        assert provider.lower() not in body.lower(), provider



# ===========================================================================
# Documentation pins (Task 15: howto, CLI reference, listings, README, CHANGELOG)
# ===========================================================================

HOWTO = REPO_ROOT / "docs" / "howto" / "agent-status.md"
CLI_REF = REPO_ROOT / "docs" / "api" / "cli-reference.md"
SLASH_COMMANDS_DOC = REPO_ROOT / "docs" / "api" / "slash-commands.md"
COMMANDS_GUIDE = REPO_ROOT / "docs" / "guides" / "features" / "commands.md"
README = REPO_ROOT / "README.md"
CHANGELOG = REPO_ROOT / "CHANGELOG.md"
STATUS_TABLE_SNIPPET = REPO_ROOT / "snippets" / "orchestrator" / "status-table.md"
ORCHESTRATOR_TEMPLATES = (
    REPO_ROOT / "agents" / "1-generic" / "orchestrator.md",
    REPO_ROOT / "agents" / "1-generic" / "_wf-orchestrator-reference.md",
)
DOC_MATRIX_PROVIDERS = (
    "Claude", "Opencode", "Gemini", "Continue", "Copilot",
    "Mammouth", "ZCode", "Codex", "KimiCode", "Hermes",
)
# Intentional must-update-on-template-change snapshots (issue #1720, Q2=A):
# these hashes pin the untouched status-table snippet and orchestrator templates.
# If a legitimate template/snippet change lands, update these digests together
# with the scope/rebaseline decision documented in the Q2 section of the howto.
EXPECTED_STATUS_TABLE_DIGEST = (
    "d6f110dbbf630f4005520a4215c071433c0c4f07d1836ae7cc849bfa75e526b2"
)
EXPECTED_ORCHESTRATOR_DIGESTS = {
    # #1794 (orchestrator 8.26.0): spec/plan pipeline guard (6-step chain,
    # write-ban/materialization, output-contract status fields). The template
    # bytes changed legitimately; Q2's no-template-change guard is re-pinned
    # together with this documented scope/rebaseline decision.
    # Intent routing stage 1b (orchestrator 8.27.0): routing text, match order
    # in §3 and first-example-only routing lines; re-pinned with the same
    # documented scope (slimming/compact/topology goldens follow the template).
    # Intent routing stage 6a (orchestrator 8.27.0, no version bump): the gated
    # pointer "Direkte Reviews und Stages mit `Auswahl:` → Rollen nach
    # `…/_selections.md`" in §3; re-pinned with the same documented scope
    # (slimming/compact/topology goldens follow the template).
    # Intent routing stage 6b Task 6 (orchestrator 8.28.0): §4 renders the
    # manifest matrix and rating line instead of the tier table and task-size
    # developer column; the effort-estimator tie-breaker and XL sentence drop;
    # §5 gains the rating check. Re-pinned with the same documented scope.
    "agents/1-generic/orchestrator.md": (
        "3d20391df6a7af6d35807bfd8b2cea63369a910b9c591dd10611529ffec2b9ad"
    ),
    "agents/1-generic/_wf-orchestrator-reference.md": (
        "0c99cf08b9a21e98e3e081f7ae916484be898a773bb22a814fe51100587343e1"
    ),
}
EXPECTED_ORCHESTRATOR_SNIPPET_FILES = sorted(
    [
        "a2a-protocol.md",
        "checkpointing.md",
        "quality-pipelines.md",
        "se-mode.md",
        "status-table.md",
    ]
)


def _parse_provider_matrix_rows(text: str) -> dict:
    matches = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 5:
            continue
        provider = cells[0].strip("`")
        if provider not in DOC_MATRIX_PROVIDERS:
            continue
        command_cell = cells[1].strip("`")
        if command_cell not in ("true", "false"):
            continue
        control = json.loads(cells[2].strip("`"))
        probe = json.loads(cells[3].strip("`"))
        behavior = " | ".join(cells[4:])
        matches.append((provider, command_cell, control, probe, behavior))
    assert len(matches) == len(DOC_MATRIX_PROVIDERS), [m[0] for m in matches]
    rows = {m[0]: m[1:] for m in matches}
    assert sorted(rows) == sorted(DOC_MATRIX_PROVIDERS)
    return rows


def _assert_provider_matrix_matches_yaml(text: str) -> None:
    caps = _capabilities()
    assert set(caps) == set(DOC_MATRIX_PROVIDERS)
    rows = _parse_provider_matrix_rows(text)
    for provider, conf in caps.items():
        command_cell, control, probe, behavior = rows[provider]
        expected_command = "true" if conf.get("commands") is True else "false"
        assert command_cell == expected_command, provider
        assert control == conf.get("worker_control_tools"), provider
        assert probe == conf.get("worker_status_probe_tools"), provider
        assert behavior.strip(), provider
        if probe:
            assert "probe" in behavior.lower(), provider
        elif conf.get("commands") is True:
            assert "--probe-state unavailable" in behavior, provider
        else:
            assert "--agent-status" in behavior, provider
    assert sum(1 for c in caps.values() if c.get("commands") is True) == 7
    assert sum(1 for c in caps.values() if c.get("commands") is False) == 3
    assert sum(1 for c in caps.values() if c.get("worker_status_probe_tools")) == 2
    assert sum(1 for c in caps.values() if not c.get("worker_status_probe_tools")) == 8


def test_slash_commands_status_row_alphabetical() -> None:
    lines = SLASH_COMMANDS_DOC.read_text(encoding="utf-8").splitlines()
    rows = [
        line for line in lines
        if re.match(r"^\|\s*`/[A-Za-z0-9-]+`\s*\|", line)
    ]
    names = [
        re.match(r"^\|\s*`/([A-Za-z0-9-]+)`", line).group(1) for line in rows
    ]
    assert names == sorted(names), names
    status_index = names.index("status")
    assert names[status_index - 1] == "set-release-checklist"
    assert names[status_index + 1] == "test-orchestration"
    status_row = rows[status_index]
    assert "read-only" in status_row.lower()
    assert "live probe" in status_row.lower()


def test_commands_guide_lists_project_status_row() -> None:
    text = COMMANDS_GUIDE.read_text(encoding="utf-8")
    heading = "## Verfügbare Framework-Commands"
    assert heading in text
    section = text.split(heading, 1)[1].split("\n---\n", 1)[0]
    rows = [
        line for line in section.splitlines()
        if line.startswith("| `/project:status` |")
    ]
    assert len(rows) == 1, rows
    assert "read-only" in rows[0]
    assert "Live-Probe" in rows[0]


def test_readme_lists_27_commands_status_and_howto_link() -> None:
    text = README.read_text(encoding="utf-8")
    actual_commands = sorted(p.stem for p in GENERIC_COMMANDS.glob("*.md"))
    assert len(actual_commands) == 27
    assert "27 commands" in text
    assert "`/status`" in text
    assert "docs/howto/agent-status.md" in text
    assert "(docs/howto/agent-status.md)" in text


def test_changelog_unreleased_mentions_status_and_1720() -> None:
    text = CHANGELOG.read_text(encoding="utf-8")
    match = re.search(r"## \[Unreleased\](.*?)(?=\n## \[|\Z)", text, re.S)
    assert match is not None, "missing [Unreleased] section"
    unreleased = match.group(1)
    assert "/status" in unreleased
    assert "#1720" in unreleased
    assert "worker_status_probe_tools" in unreleased


@pytest.mark.parametrize(
    "doc", [HOWTO, CLI_REF], ids=["howto", "cli-reference"]
)
def test_docs_have_yaml_derived_ten_provider_matrix(doc: Path) -> None:
    text = doc.read_text(encoding="utf-8")
    _assert_provider_matrix_matches_yaml(text)
    lower = text.lower()
    assert "worker_status_probe_tools" in text
    assert "worker_control_tools" in text
    assert "dual-use" in lower
    assert "SendMessage" in text and "send_message" in text
    assert "opt_in_capabilities" in text
    assert "provider-options" in text
    assert re.search(r"(?is)(not|nicht).{0,80}opt_in_capabilities", text)
    assert (
        "overridable" in lower or "overridden" in lower or "überschreibbar" in lower
    )
    assert "surface_verified_state.commands" in text
    assert "UNVERIFIED" in text
    assert "TaskStop" in text
    assert "send_input" in text and "close_agent" in text and "wait_agent" in text
    assert "interrupt" in lower and "stop" in lower and "kill" in lower
    assert "kontroll-/nicht-query-tools" in lower or "control/non-query tools" in lower


def test_howto_header_liveness_config_and_status_semantics() -> None:
    text = HOWTO.read_text(encoding="utf-8")
    for token in ("Zweck:", "Scope:", "Quelle", "2026-12-30"):
        assert token in text, token
    for token in (
        "agent_status", "enabled", "cadence", "interval_seconds", "format", "detail",
        "liveness", "stall_after_minutes", "resolve_liveness_thresholds",
        "dead", "Terminal-Signal", "blocked_reason", "unknown", "not_applicable",
        "suspect_stalled", "alive", "Q5=A", "Q6=A",
    ):
        assert token in text, token
    for threshold in (
        "10 min", "15 min", "20 min", "30 min", "60 min", "90 min",
    ):
        assert threshold in text, threshold
    assert "table" in text and "list" in text and "compact" in text and "json" in text
    assert "summary" in text and "normal" in text and "full" in text
    assert "--detail" in text and "--details" in text
    assert "mehrdeutige" in text.lower()


def test_howto_live_probe_protocol_and_boundaries() -> None:
    text = HOWTO.read_text(encoding="utf-8")
    lower = text.lower()
    for token in (
        "status_probe.py", "--status-probe-merge", "--agent-status",
        "--probe-response", "--probe-state", "worker_status_probe_tools",
        "status-query-v1", "status-response-v1", "response_contract",
        "source=\"probe\"", "PROBE_TEXT_LIMITS", "role",
    ):
        assert token in text, token
    assert I2_HINT in text
    assert "keine Probe-Flags" in text or "keine\n  Probe-Flags" in text
    assert "kein Retry" in text.lower() or "kein retry" in lower
    assert "kein polling" in lower and "keine schleife" in lower
    assert "reply_within_seconds" in text
    assert "reply_within_seconds: 60" in text
    assert "60 Sekunden" in text
    assert "PROBE_TIME_BUDGET_SECONDS = 60" in text
    assert "Worker ohne Handler" in text
    assert "best-effort" in lower
    assert "timeout" in lower and "invalid" in lower and "unavailable" in lower
    assert "fail-soft" in lower
    assert "probe > checkpoint > ledger > progress > handoff > viz" in text
    assert "role" in lower and "optional" in lower
    assert "detail=full" in text and "progress" in lower
    assert "SourceGap(probe, missing" in text
    assert "Überlänge" in text and "keine Kürzung" in text
    assert "Host-Pfad" in text and "Secret" in text
    assert "#1672" in text
    assert "query-only" in lower
    assert "keine Kontrolle" in text
    assert "CLI-Fallback ohne Probe" in text
    assert "python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status" in text
    discovery = (
        "python3 {{AGENT_META_REL_PATH}}scripts/sync.py "
        "--agent-status $ARGUMENTS --format json"
    )
    assert discovery in text
    discovery_lines = [
        line for line in text.splitlines() if discovery in line
    ]
    for line in discovery_lines:
        trailing = line.split("--format json", 1)[1]
        assert trailing.strip("` ").strip() == "", line
    assert "--status-probe-merge $ARGUMENTS --probe-response -" in text
    assert "--status-probe-merge $ARGUMENTS --probe-state unavailable" in text


def test_cli_reference_documents_both_status_modes() -> None:
    text = CLI_REF.read_text(encoding="utf-8")
    assert "## Agent Status (`--agent-status`)" in text
    assert "## Status Probe Merge (`--status-probe-merge`)" in text
    for flag in (
        "--agent-status", "--session", "--all", "--format", "--detail",
        "--status-probe-merge", "--probe-response", "--probe-state",
    ):
        assert flag in text, flag
    assert "--details" in text
    assert "ambiguous" in text.lower()
    assert "Handler order (F5)" in text
    assert "enabled: false" in text
    assert "probe file/stdin I/O" in text
    assert "before" in text.lower() and "collect_status" in text
    assert re.search(r"no provider-name\s+branching", text.lower())
    assert "provider ==" in text
    assert "status-query-v1" in text and "status-response-v1" in text
    assert "response_contract" in text
    assert "reply_within_seconds" in text
    assert "60 s total budget" in text
    assert "no retry" in text.lower()
    assert "probe > checkpoint > ledger > progress > handoff > viz" in text
    assert "SourceGap(probe, missing" in text
    assert "no truncation" in text
    assert "progress" in text.lower() and "detail=full" in text
    assert "#1672" in text
    assert "fail-soft" in text.lower()
    assert (
        "python3 {{AGENT_META_REL_PATH}}scripts/sync.py --agent-status" in text
    )
    assert "CLI fallback" in text


# ===========================================================================
# Q2=A proactive usage pins and no-template-change guard (Task 16)
# ===========================================================================


def test_q2_proactive_section_and_compact_renderer_call() -> None:
    text = HOWTO.read_text(encoding="utf-8")
    assert "## Proaktive Aktualisierung (Q2=A)" in text
    assert (
        "python3 {{AGENT_META_REL_PATH}}scripts/sync.py "
        "--agent-status --format compact"
    ) in text
    assert "BARRIER" in text
    assert "Batch-Abschluss" in text
    assert "Batch-Mitglied" in text
    assert "snippets/orchestrator/status-table.md" in text
    assert "Call-/Renderer-Nutzung" in text
    assert "advisory" in text
    assert "cadence" in text and "interval_seconds" in text


def test_q2_proactive_howto_no_push_no_daemon_and_manual_fallback() -> None:
    text = HOWTO.read_text(encoding="utf-8")
    lower = text.lower()
    assert "event-/intervall-push" in lower
    assert "kein proaktiver push" in lower
    assert "daemon" in lower and "timer" in lower and "poller" in lower
    assert "on-demand" in lower
    assert "manueller fallback" in lower
    assert "keine Änderung an" in text
    assert "orchestrator-templates" in lower
    assert "kein neues agent-rendering" in lower


def test_q2_no_template_or_snippet_change() -> None:
    # Intentional must-update-on-template-change snapshots: the hashes above
    # pin snippet/template bytes; update them only with a documented scope
    # and rebaseline decision (see Q2 section of docs/howto/agent-status.md).
    snippet_dir = REPO_ROOT / "snippets" / "orchestrator"
    assert sorted(p.name for p in snippet_dir.glob("*")) == (
        EXPECTED_ORCHESTRATOR_SNIPPET_FILES
    )
    digest = hashlib.sha256(STATUS_TABLE_SNIPPET.read_bytes()).hexdigest()
    assert digest == EXPECTED_STATUS_TABLE_DIGEST
    for rel, expected in EXPECTED_ORCHESTRATOR_DIGESTS.items():
        template = REPO_ROOT / rel
        assert hashlib.sha256(template.read_bytes()).hexdigest() == expected, rel
    for path in (STATUS_TABLE_SNIPPET,) + ORCHESTRATOR_TEMPLATES:
        text = path.read_text(encoding="utf-8")
        for marker in ("--agent-status", "--format compact", "status_probe", "agent_status"):
            assert marker not in text, (path, marker)
