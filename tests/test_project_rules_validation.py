"""Project-owned rules: semantic validator (#1349, plan task PRJ-03).

``validate_project_rules`` turns declaration defects into hard errors
(name, collision, duplicate source, path, self-reference) and reports an
unresolvable options-only entry as a warning.
"""

from pathlib import Path

import pytest

from lib.rules import MAX_PROJECT_RULE_BYTES, validate_project_rules

REPO_ROOT = Path(__file__).resolve().parents[1]


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _meta_root(tmp_path: Path) -> Path:
    root = tmp_path / "agent-meta"
    _write(root / "rules" / "1-generic" / "sync-interface.md", "# Sync Interface\n\nBody.\n")
    return root


def _repo_config() -> dict:
    from lib.config import load_config

    return load_config(REPO_ROOT / ".meta-config" / "project.yaml")


def _names(errors: list[str]) -> str:
    return "\n".join(errors)


# ---------------------------------------------------------------------------
# Name rules -- declarations only
# ---------------------------------------------------------------------------

def test_name_rules_only_for_declarations(tmp_path):
    root = _meta_root(tmp_path)
    config = {"rules": {
        "bad name": {"text": "# Bad\n"},
        "_x": {"text": "# Bad\n"},
        "speech-mode": {"text": "# Bad\n"},
        "mcp-x": {"text": "# Bad\n"},
        "tool-x": {"text": "# Bad\n"},
    }}

    errors = _names(validate_project_rules(config, tmp_path, root))
    for name in ("bad name", "_x", "speech-mode", "mcp-x", "tool-x"):
        assert name in errors, f"no hard error for declaration '{name}'"

    # An options override is not a declaration: name rules do not apply.
    assert validate_project_rules(
        {"rules": {"mcp-x": {"channel": "skill"}}}, tmp_path, root,
    ) == []


# ---------------------------------------------------------------------------
# Collisions with the framework namespace, MCP/tool rules and external skills
# ---------------------------------------------------------------------------

def test_collision_with_framework_and_registry_names():
    config = _repo_config()
    config = {**config, "rules": {**config.get("rules", {}), **{
        "sync-interface": {"text": "# Collision\n"},          # framework stem
        "mcp-playwright": {"text": "# Collision\n"},          # active MCP rule
        "tool-graphify": {"text": "# Collision\n"},            # active tool rule
        "reqogniloom-risk-analyst": {"text": "# Collision\n"},  # external skill id
    }}, "external-skills": {"reqogniloom-risk-analyst": {"enabled": True}}}

    errors = validate_project_rules(config, REPO_ROOT, REPO_ROOT)
    collisions = [error for error in errors if "collides with" in error]
    for name in ("sync-interface", "mcp-playwright", "tool-graphify",
                 "reqogniloom-risk-analyst"):
        assert any(f"'{name}'" in error for error in collisions), (
            f"no collision reported for '{name}':\n{_names(errors)}"
        )


# ---------------------------------------------------------------------------
# Duplicate source: declaration vs. foreign file in the project rule dir
# ---------------------------------------------------------------------------

def test_duplicate_source_vs_file(tmp_path):
    root = _meta_root(tmp_path)
    project = tmp_path / "project"
    target = project / ".claude" / "3-project" / "rules" / "house-style.md"
    _write(target, "# Foreign\n")
    config = {"rules": {"house-style": {"text": "# Declared\n"}}}

    errors = validate_project_rules(config, project, root)
    assert any("house-style" in error and "already exists" in error for error in errors)

    # A managed file is this rule's own materialization, not a conflicting source.
    _write(target.parent / ".agent-meta-managed", "house-style.md\n")
    assert validate_project_rules(config, project, root) == []


# ---------------------------------------------------------------------------
# Path validity
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["parent", "absolute", "symlink"])
def test_path_escape_and_symlink(tmp_path, kind):
    root = _meta_root(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside\n", encoding="utf-8")

    if kind == "parent":
        declaration = {"source": "../outside.md"}
        expected = "escapes the project root"
    elif kind == "absolute":
        declaration = {"source": str(outside)}
        expected = "must be relative"
    else:
        link = project / "docs" / "link.md"
        link.parent.mkdir(parents=True)
        link.symlink_to(outside)
        declaration = {"source": "docs/link.md"}
        expected = "escapes the project root"

    errors = validate_project_rules(
        {"rules": {"esc": declaration}}, project, root,
    )
    assert any("esc" in error and expected in error for error in errors), _names(errors)


@pytest.mark.parametrize("kind,expected", [
    ("missing", "does not exist"),
    ("directory", "regular"),
    ("suffix", ".md"),
    ("encoding", "UTF-8"),
])
def test_path_must_be_regular_utf8_markdown_file(tmp_path, kind, expected):
    root = _meta_root(tmp_path)
    project = tmp_path / "project"
    docs = project / "docs"
    docs.mkdir(parents=True)

    if kind == "missing":
        rel = "docs/missing.md"
    elif kind == "directory":
        (docs / "dir.md").mkdir()
        rel = "docs/dir.md"
    elif kind == "suffix":
        _write(docs / "note.txt", "# Note\n")
        rel = "docs/note.txt"
    else:
        (docs / "bad.md").write_bytes(b"# Bad\n\xff\xfe\n")
        rel = "docs/bad.md"

    errors = validate_project_rules(
        {"rules": {"broken": {"source": rel}}}, project, root,
    )
    assert any("broken" in error and expected in error for error in errors), _names(errors)


def test_size_limit_source_and_text(tmp_path):
    root = _meta_root(tmp_path)
    project = tmp_path / "project"
    oversized = b"x" * (MAX_PROJECT_RULE_BYTES + 1)
    _write(project / "docs" / "big.md", oversized.decode("ascii"))
    _write(project / "docs" / "exact.md", ("x" * MAX_PROJECT_RULE_BYTES))

    for declaration in (
        {"source": "docs/big.md"},
        {"text": oversized.decode("ascii")},
    ):
        errors = validate_project_rules(
            {"rules": {"big": declaration}}, project, root,
        )
        assert any(
            "big" in error and str(MAX_PROJECT_RULE_BYTES) in error for error in errors
        ), _names(errors)

    # The limit is an upper bound: exactly 32 KiB is still valid.
    assert validate_project_rules(
        {"rules": {"exact": {"source": "docs/exact.md"}}}, project, root,
    ) == []


def test_self_reference_rejected(tmp_path):
    root = _meta_root(tmp_path)
    project = tmp_path / "project"
    _write(project / ".claude" / "3-project" / "rules" / "loop.md", "# Loop\n")

    errors = validate_project_rules(
        {"rules": {"loop": {"source": ".claude/3-project/rules/loop.md"}}},
        project, root,
    )
    assert any(
        "loop" in error and "project rule directory" in error for error in errors
    ), _names(errors)


# ---------------------------------------------------------------------------
# Two syncs: the first sync's own skill-channel artifact is not a collision
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("with_managed_index", [True, False])
def test_skill_channel_rule_survives_the_second_sync(tmp_path, with_managed_index):
    """B1: the second sync must not collide with the first sync's SKILL.md.

    Goes through ``load_config`` (which runs the same validator as a sync), so
    the real entry point is covered, not only ``sync_rules()``. The generated
    skill directory is excluded either by the shared skills managed index or,
    when that index is missing, by the declared rule stem itself.
    """
    from lib.config import load_config

    project = tmp_path / "project"
    config_path = project / ".meta-config" / "project.yaml"
    _write(config_path, (
        'agent-meta-version: "2.0.0-beta.16"\n'
        "ai-providers:\n- Claude\n"
        "dod-preset: rapid-prototyping\n"
        "roles:\n- orchestrator\n"
        "project:\n  name: probe\n  prefix: pb\n  short: probe\n"
        "rules:\n"
        "  house-style:\n"
        "    text: |\n"
        "      # House Style\n"
        "\n"
        "      Body.\n"
        "    channel: skill\n"
    ))

    # First sync: the declaration validates and renders to the skill channel.
    config = load_config(config_path)
    assert validate_project_rules(config, project, REPO_ROOT) == []
    skills_dir = project / ".claude" / "skills"
    _write(skills_dir / "house-style" / "SKILL.md", "# House Style\n\nBody.\n")
    if with_managed_index:
        _write(skills_dir / ".agent-meta-managed", "house-style\n")

    # Second sync: the same config is loaded again, now with the generated
    # skill on disk. It must not be reported as a colliding skill.
    config = load_config(config_path)
    assert validate_project_rules(config, project, REPO_ROOT) == []


# ---------------------------------------------------------------------------
# Options-only entries
# ---------------------------------------------------------------------------

def test_options_only_entry_warns(tmp_path, caplog):
    root = _meta_root(tmp_path)

    with caplog.at_level("WARNING"):
        errors = validate_project_rules(
            {"rules": {"typo-name": {"channel": "skill"}}}, tmp_path, root,
        )

    assert errors == []
    assert any(
        "typo-name" in record.message
        and "declare it with text/source/path" in record.message
        for record in caplog.records
    ), [record.message for record in caplog.records]


def test_active_mcp_override_does_not_warn(caplog):
    config = _repo_config()
    config = {**config, "rules": {
        **config.get("rules", {}), "mcp-playwright": {"channel": "skill"},
    }}

    with caplog.at_level("WARNING"):
        errors = validate_project_rules(config, REPO_ROOT, REPO_ROOT)

    assert errors == []
    assert not any("mcp-playwright" in record.message for record in caplog.records)
