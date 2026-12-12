"""Project-owned rules: source collection and channel routing (#1349).

Covers plan tasks PRJ-02 (``RuleSource`` + project layer), PRJ-05 (options and
channel routing), PRJ-06 (skill-channel universe), PRJ-07 (foreign target
ownership) and the AC-23 follow-up (project rules survive the embedded skill
table filter).
"""

from pathlib import Path
import subprocess
import sys

import pytest

from lib.log import SyncLog
from lib.rules import RuleSource, collect_rule_sources, sync_rules


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _project_config(text: str, **options) -> dict:
    return {"rules": {"house-style": {**options, "text": text}}}


# ---------------------------------------------------------------------------
# PRJ-02 -- RuleSource and the project layer
# ---------------------------------------------------------------------------

def test_collect_rule_sources_requires_project_root(tmp_path):
    with pytest.raises(TypeError):
        collect_rule_sources(tmp_path, [], config={})


def test_project_layer_appended_after_platform(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write(agent_meta_root / "rules" / "0-external" / "ext.md", "# External\n")
    _write(agent_meta_root / "rules" / "1-generic" / "gen.md", "# Generic\n")
    _write(agent_meta_root / "rules" / "2-platform" / "claude-plat.md", "# Platform\n")
    config = {
        "platforms": ["claude"],
        "rules": {"house-style": {"text": "# House style\n"}},
    }

    sources = collect_rule_sources(
        agent_meta_root, ["claude"], config=config, project_root=project_root,
    )

    assert [source.layer for source in sources] == [
        "0-external", "1-generic", "2-platform", "3-project",
    ]
    project = sources[-1]
    assert project.output_name == "house-style.md"
    assert project.read_text() == "# House style\n"


def test_rule_source_read_text_prefers_content(tmp_path):
    file_path = tmp_path / "rule.md"
    file_path.write_text("from file\n", encoding="utf-8")

    assert RuleSource(
        output_name="rule.md", layer="3-project", path=file_path,
        content="from content\n",
    ).read_text() == "from content\n"
    assert RuleSource(
        output_name="rule.md", layer="1-generic", path=file_path, content=None,
    ).read_text() == "from file\n"


# ---------------------------------------------------------------------------
# PRJ-05 -- options, description precedence and channel routing
# ---------------------------------------------------------------------------

def test_skill_table_never_drops_project_rule(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    table = "# House\n\n| Skill | Wann |\n|---|---|\n| no-such-skill | never |\n"
    log = SyncLog()

    sync_rules(
        agent_meta_root, project_root, _project_config(table), log, dry_run=False,
        provider="Claude", provider_config={"Claude": {"has_rules": True}},
        variables={}, active_set=frozenset(),
    )

    target = project_root / ".claude" / "rules" / "house-style.md"
    assert target.exists(), "a project rule must never be dropped by the skill table"
    assert "no-such-skill" in target.read_text(encoding="utf-8")
    assert any("house-style" in warning for warning in log.warnings), log.warnings


def test_no_skill_channel_embeds_project_rule(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"

    sync_rules(
        agent_meta_root, project_root, _project_config("# House\n", channel="skill"),
        SyncLog(), dry_run=False, provider="Gemini",
        provider_config={"Gemini": {"has_rules": True}}, variables={},
        rules_dir=".gemini/rules", active_set=frozenset(),
    )

    # No skill channel for this provider: embed instead of dropping.
    assert (project_root / ".gemini" / "rules" / "house-style.md").exists()
    assert not (project_root / ".gemini" / "skills" / "house-style" / "SKILL.md").exists()


def test_always_apply_for_continue(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    provider_config = {
        "Continue": {"has_rules": True, "capabilities": ["rules-always-apply"]},
    }
    rule_path = project_root / ".continue" / "rules" / "house-style.md"

    sync_rules(
        agent_meta_root, project_root, _project_config("# House\n\nBody.\n"), SyncLog(),
        dry_run=False, provider="Continue", provider_config=provider_config,
        variables={}, rules_dir=".continue/rules", active_set=frozenset(),
    )
    text = rule_path.read_text(encoding="utf-8")
    assert "alwaysApply: false" in text
    assert "description:" in text

    # An explicit alwaysApply: true wins over the capability default.
    sync_rules(
        agent_meta_root, project_root,
        _project_config("# House\n\nBody.\n", alwaysApply=True), SyncLog(),
        dry_run=False, provider="Continue", provider_config=provider_config,
        variables={}, rules_dir=".continue/rules", active_set=frozenset(),
    )
    assert "alwaysApply: false" not in rule_path.read_text(encoding="utf-8")


def test_project_content_uses_placeholder_escape(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"

    sync_rules(
        agent_meta_root, project_root, _project_config("Literal {{%VAR%}} stays.\n"),
        SyncLog(), dry_run=False, provider="Claude",
        provider_config={"Claude": {"has_rules": True}}, variables={"VAR": "replaced"},
        active_set=frozenset(),
    )

    text = (project_root / ".claude" / "rules" / "house-style.md").read_text(
        encoding="utf-8")
    assert "{{VAR}}" in text
    assert "replaced" not in text


# ---------------------------------------------------------------------------
# PRJ-06 -- the skill-channel universe contains the project layer
# ---------------------------------------------------------------------------

def test_project_skill_rule_survives_two_syncs_without_delete(tmp_path):
    from lib.skill_channel import sweep_orphan_skill_channel_rules
    from lib.sync_pipeline import _skill_channel_universe

    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    config = {"platforms": [], "rules": {
        "house-style": {"text": "# House\n\nBody.\n", "channel": "skill"},
    }}
    provider_config = {"Claude": {
        "skills_dir": ".claude/skills", "capabilities": ["native-skill-channel"],
    }}
    skills_dir = project_root / ".claude" / "skills"
    log = SyncLog()

    for _run in range(2):
        sync_rules(
            agent_meta_root, project_root, config, log, dry_run=False,
            provider="Claude", provider_config=provider_config, variables={},
            active_set=frozenset(),
        )
        sweep_orphan_skill_channel_rules(
            project_root, skills_dir,
            _skill_channel_universe(agent_meta_root, config, project_root),
            log, False,
        )

    assert (skills_dir / "house-style" / "SKILL.md").exists()
    assert not any(
        "DELETE" in action and "house-style" in action for action in log.actions
    ), log.actions


# ---------------------------------------------------------------------------
# PRJ-07 -- foreign ownership in the provider rules directory
# ---------------------------------------------------------------------------

def _sync_claude(agent_meta_root, project_root, config, log, **kwargs):
    return sync_rules(
        agent_meta_root, project_root, config, log, dry_run=False,
        provider="Claude", provider_config={"Claude": {"has_rules": True}},
        variables={}, active_set=frozenset(), **kwargs,
    )


def test_foreign_target_file_is_never_overwritten(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    foreign = project_root / ".claude" / "rules" / "house-style.md"
    _write(foreign, "user-owned\n")
    log = SyncLog()

    exit_code = _sync_claude(
        agent_meta_root, project_root, _project_config("# House\n"), log,
    )

    assert foreign.read_text(encoding="utf-8") == "user-owned\n"
    assert exit_code == 1
    assert any("house-style" in error for error in log.errors), log.errors
    assert any("house-style" in skipped for skipped in log.skipped), log.skipped


def test_other_provider_still_writes(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write(project_root / ".claude" / "rules" / "house-style.md", "user-owned\n")

    claude_code = _sync_claude(
        agent_meta_root, project_root, _project_config("# House\n"), SyncLog(),
    )
    continue_code = sync_rules(
        agent_meta_root, project_root, _project_config("# House\n"), SyncLog(),
        dry_run=False, provider="Continue",
        provider_config={"Continue": {"has_rules": True}}, variables={},
        rules_dir=".continue/rules", active_set=frozenset(),
    )

    assert claude_code == 1
    assert continue_code == 0
    assert (project_root / ".continue" / "rules" / "house-style.md").exists()


def test_exit_code_one_on_provider_error(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write(project_root / ".claude" / "rules" / "house-style.md", "user-owned\n")

    exit_code = 0
    for provider, rules_dir in (
        ("Claude", None),
        ("Continue", ".continue/rules"),
    ):
        exit_code |= sync_rules(
            agent_meta_root, project_root, _project_config("# House\n"), SyncLog(),
            dry_run=False, provider=provider,
            provider_config={"Claude": {"has_rules": True},
                             "Continue": {"has_rules": True}},
            variables={}, rules_dir=rules_dir, active_set=frozenset(),
        )

    assert exit_code == 1


def test_process_exits_one_on_provider_error(tmp_path):
    """AC-20 at process level: a NORMAL sync must not stay green when a
    declared rule could not be delivered to one provider (foreign target).

    The unit above only proves the return value; without wiring the count
    through the pipeline the CLI would still exit 0.
    """
    repo_root = Path(__file__).resolve().parents[1]
    (tmp_path / ".meta-config").mkdir()
    (tmp_path / ".meta-config" / "project.yaml").write_text(
        "project:\n  name: t\n  prefix: t\n"
        "ai-providers: [Claude, Continue]\n"
        "roles: [orchestrator]\n"
        "rules:\n"
        "  house-style:\n"
        "    text: '# House\\n'\n",
        encoding="utf-8",
    )
    foreign = tmp_path / ".claude" / "rules" / "house-style.md"
    _write(foreign, "user-owned\n")

    result = subprocess.run(
        [sys.executable, str(repo_root / "scripts" / "sync.py")],
        cwd=tmp_path, capture_output=True, text=True,
    )

    assert result.returncode == 1, result.stdout[-2000:] + result.stderr[-2000:]
    assert foreign.read_text(encoding="utf-8") == "user-owned\n"
    # The other provider still received the rule (skip is provider-local).
    assert (tmp_path / ".continue" / "rules" / "house-style.md").exists()


# ---------------------------------------------------------------------------
# AC-23 follow-up -- project rules survive the embedded skill-table filter
# ---------------------------------------------------------------------------

def test_project_rule_survives_embedded_skill_table_filter(tmp_path):
    from lib.config import build_variables, load_config
    from lib.context import _build_managed_block
    from lib.providers import load_providers_config

    repo_root = Path(__file__).resolve().parents[1]
    config = dict(load_config(repo_root / ".meta-config" / "project.yaml"))
    config["ai-providers"] = ["Opencode"]
    config["rules"] = {"house-style": {"text": (
        "# House\n\n| Skill | Wann |\n|---|---|\n| no-such-skill | never |\n"
    )}}
    variables, _warnings = build_variables(config, repo_root, tmp_path)
    log = SyncLog()

    block = _build_managed_block(
        repo_root, config, variables, log, provider="Opencode",
        provider_config=load_providers_config(repo_root), project_root=tmp_path,
        active_set=frozenset(),
    )

    assert "no-such-skill" in block, "project rule must not be dropped by the skill table"
    assert any("house-style" in warning for warning in log.warnings), log.warnings
