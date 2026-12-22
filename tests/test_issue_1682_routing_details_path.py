"""Issue #1682: lazy detail path placeholders must resolve in rules + context.

With ``orchestrator.mode: main-chat`` the active ``use-orchestrator.md`` branch
references ``{{PIPELINE_DETAILS_DIR}}`` and ``{{ROUTING_DETAILS_PATH}}``.
Previously only ``agent_sync._build_provider_vars`` supplied
``ROUTING_DETAILS_PATH``; the rules renderer and the embedded-rules context
renderer knew neither placeholder, so generated rules and ``AGENTS.md`` carried
the literal tokens.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from lib.config import build_variables
from lib.context import _build_managed_block
from lib.intent_routing import resolve_routing_detail_path
from lib.log import SyncLog
from lib.pipelines import resolve_pipeline_details_dir
from lib.providers import (
    effective_runtime_gate_tier,
    load_provider_capabilities,
    load_providers_config,
    runtime_gate_vars,
)
from lib.rules import _merged_rule_vars
from lib.variables import strip_inactive_conditional_blocks, substitute

REPO_ROOT = Path(__file__).resolve().parents[1]
RULES_DIR = REPO_ROOT / "rules" / "1-generic"
USE_ORCHESTRATOR = RULES_DIR / "use-orchestrator.md"
_TOKEN_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


def _main_chat_config() -> dict:
    return {
        "ai-providers": ["Claude", "Opencode"],
        "roles": ["orchestrator", "developer", "git"],
        "orchestrator": {"mode": "main-chat"},
        "project": {
            "name": "issue-1682-main-chat",
            "prefix": "i1682",
            "short": "issue1682",
        },
    }


def _rule_variables(config: dict, provider: str) -> tuple[dict, dict, dict]:
    provider_config = load_providers_config(REPO_ROOT, config)
    variables, _warnings = build_variables(config, REPO_ROOT)
    merged = _merged_rule_vars(
        REPO_ROOT,
        REPO_ROOT,
        config,
        provider,
        provider_config[provider],
        variables,
        active_set=frozenset({"orchestrator", "developer", "git"}),
        provider_config=provider_config,
    )
    return merged, provider_config[provider], variables


def test_every_generic_rule_placeholder_has_a_supplier():
    """Lint: every raw ``{{VAR}}`` in rules/1-generic/*.md is supplied."""
    placeholders: dict[str, set[str]] = {}
    for path in sorted(RULES_DIR.glob("*.md")):
        # Escaped docs examples use {{%VAR%}} and do not match _TOKEN_RE.
        for match in _TOKEN_RE.finditer(path.read_text(encoding="utf-8")):
            placeholders.setdefault(match.group(1), set()).add(path.name)

    provider_config = load_providers_config(REPO_ROOT)
    configs = (
        {},
        _main_chat_config(),
    )
    supplied: set[str] = set()
    for config in configs:
        variables, _warnings = build_variables(config, REPO_ROOT)
        supplied.update(variables)
        for provider, pc in provider_config.items():
            merged = _merged_rule_vars(
                REPO_ROOT,
                REPO_ROOT,
                config,
                provider,
                pc,
                variables,
                active_set=frozenset(),
                provider_config=provider_config,
            )
            supplied.update(merged)

    missing = {
        var: sorted(files)
        for var, files in placeholders.items()
        if var not in supplied
    }
    assert missing == {}


@pytest.mark.parametrize("provider", ["Claude", "Opencode"])
def test_merged_rule_vars_supplies_detail_paths(provider):
    merged, pc, _variables = _rule_variables(_main_chat_config(), provider)
    assert merged["PIPELINE_DETAILS_DIR"] == resolve_pipeline_details_dir(pc, provider)
    assert merged["ROUTING_DETAILS_PATH"] == resolve_routing_detail_path(pc, provider)


def test_use_orchestrator_main_chat_renders_resolved_paths_without_warning():
    merged, pc, _variables = _rule_variables(_main_chat_config(), "Claude")
    log = SyncLog()
    rendered = substitute(
        USE_ORCHESTRATOR.read_text(encoding="utf-8"),
        merged,
        "rules/1-generic/use-orchestrator.md",
        log,
    )
    rendered = strip_inactive_conditional_blocks(rendered, merged, log=log)

    expected = resolve_routing_detail_path(pc, "Claude")
    assert f"`Read {expected}`" in rendered
    assert "`Read .claude/pipeline-details/<pipeline-name>.md`" in rendered
    assert "{{" not in rendered
    assert not [
        w for w in log.warnings
        if "ROUTING_DETAILS_PATH" in w or "PIPELINE_DETAILS_DIR" in w
    ]


def test_routing_details_path_honors_detail_file_switch():
    config = _main_chat_config()
    provider_config = load_providers_config(REPO_ROOT, config)
    variables, _warnings = build_variables(config, REPO_ROOT)
    variables["ROUTING_DETAILS_ENABLED"] = "false"
    merged = _merged_rule_vars(
        REPO_ROOT,
        REPO_ROOT,
        config,
        "Claude",
        provider_config["Claude"],
        variables,
        active_set=frozenset({"orchestrator", "developer", "git"}),
        provider_config=provider_config,
    )
    assert merged["ROUTING_DETAILS_PATH"] == ""

    rendered = substitute(
        USE_ORCHESTRATOR.read_text(encoding="utf-8"),
        merged,
        "rules/1-generic/use-orchestrator.md",
        SyncLog(),
    )
    rendered = strip_inactive_conditional_blocks(rendered, merged)
    assert "Volle Routing-Details" not in rendered
    assert "{{" not in rendered


def test_strict_mode_rule_output_is_unchanged_by_detail_path_supplier():
    config = _main_chat_config()
    config["orchestrator"] = {"mode": "strict"}
    merged, _pc, _variables = _rule_variables(config, "Claude")
    log = SyncLog()
    rendered = substitute(
        USE_ORCHESTRATOR.read_text(encoding="utf-8"),
        merged,
        "rules/1-generic/use-orchestrator.md",
        log,
    )
    rendered = strip_inactive_conditional_blocks(rendered, merged, log=log)

    legacy = {
        key: value for key, value in merged.items()
        if key not in ("PIPELINE_DETAILS_DIR", "ROUTING_DETAILS_PATH")
    }
    legacy_rendered = substitute(
        USE_ORCHESTRATOR.read_text(encoding="utf-8"),
        legacy,
        "rules/1-generic/use-orchestrator.md",
        SyncLog(),
    )
    legacy_rendered = strip_inactive_conditional_blocks(legacy_rendered, legacy)

    assert rendered == legacy_rendered
    assert "Main-Chat Mode" not in rendered
    assert "routing-details.md" not in rendered
    assert "pipeline-details" not in rendered
    assert "{{" not in rendered


def test_context_embedded_rule_block_resolves_detail_paths():
    config = _main_chat_config()
    provider_config = load_providers_config(REPO_ROOT, config)
    variables, _warnings = build_variables(config, REPO_ROOT)
    registry = load_provider_capabilities(REPO_ROOT)
    pc = provider_config["Opencode"]
    tier = effective_runtime_gate_tier("Opencode", config, provider_config, registry)
    variables.update(
        runtime_gate_vars(pc, registry.get("Opencode", {}), config, tier=tier)
    )
    block = _build_managed_block(
        REPO_ROOT,
        config,
        variables,
        SyncLog(),
        provider="Opencode",
        provider_config=provider_config,
        project_root=REPO_ROOT,
        active_set=frozenset({"orchestrator", "developer", "git"}),
    )
    assert "`Read .opencode/routing-details.md`" in block
    assert "`Read .opencode/pipeline-details/<pipeline-name>.md`" in block
    assert "{{" not in block


def test_generated_main_chat_rules_and_agents_md_have_resolved_existing_paths(tmp_path):
    """End-to-end: main-chat sync writes resolved pointers and target files."""
    project = tmp_path / "project"
    config_dir = project / ".meta-config"
    config_dir.mkdir(parents=True)
    (config_dir / "project.yaml").write_text(
        """\
ai-providers:
- Claude
- Opencode
dod-preset: rapid-prototyping
platforms: []
roles:
- orchestrator
- developer
- git
orchestrator:
  mode: main-chat
project:
  name: issue-1682-sync
  prefix: i1682
  short: issue1682
variables:
  PROJECT_NAME: issue-1682-sync
  PROJECT_DESCRIPTION: Issue 1682 end-to-end
  PROJECT_GOAL: Issue 1682 end-to-end
  GIT_PLATFORM: GitHub
  GIT_REMOTE_URL: https://github.com/example/issue1682
  GIT_MAIN_BRANCH: main
  TEST_COMMAND: pytest -q
rules-preset: default
speech-mode: full
tier-preset: Normal
se-focus: false
max-parallel-agents: 2
conventions-preset: default
debug-mode: false
allow-committed-secrets: false
""",
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "sync.py"),
            "--config",
            str(config_dir / "project.yaml"),
        ],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=180,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output[-2000:]
    assert "Variable ROUTING_DETAILS_PATH not in config" not in output
    assert "Variable PIPELINE_DETAILS_DIR not in config" not in output

    rule_file = project / ".claude" / "rules" / "use-orchestrator.md"
    rule_text = rule_file.read_text(encoding="utf-8")
    assert "{{" not in rule_text
    assert "`Read .claude/routing-details.md`" in rule_text
    assert "`Read .claude/pipeline-details/<pipeline-name>.md`" in rule_text
    assert (project / ".claude" / "routing-details.md").is_file()
    assert (project / ".claude" / "pipeline-details").is_dir()

    agents_text = (project / "AGENTS.md").read_text(encoding="utf-8")
    assert "{{" not in agents_text
    assert "`Read .opencode/routing-details.md`" in agents_text
    assert "`Read .opencode/pipeline-details/<pipeline-name>.md`" in agents_text
    assert (project / ".opencode" / "routing-details.md").is_file()
    assert (project / ".opencode" / "pipeline-details").is_dir()
