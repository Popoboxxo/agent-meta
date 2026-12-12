"""Project-owned rules: source collection and channel routing (#1349).

Covers plan tasks PRJ-02 (``RuleSource`` + project layer), PRJ-05 (options and
channel routing), PRJ-06 (skill-channel universe) and PRJ-07 (foreign target
ownership).
"""

from pathlib import Path

import pytest

from lib.rules import RuleSource, collect_rule_sources


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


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
