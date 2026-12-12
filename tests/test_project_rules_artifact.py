"""Project-owned rules: declaration resolution and managed artifact (#1349).

Covers plan tasks PRJ-01 (resolution model) and PRJ-04 (materialization). The
project layer is declared in ``project.yaml: rules:`` and materialized as a
managed artifact under ``.claude/3-project/rules/`` (spec
SPEC-project-owned-rules-2026-12-11).
"""

from pathlib import Path

from lib.rules import resolve_project_rules


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


# ---------------------------------------------------------------------------
# PRJ-01 -- declaration model and resolution
# ---------------------------------------------------------------------------

def test_resolve_inline_text(tmp_path):
    config = {
        "rules": {
            "house-style": {
                "text": "Every public function gets a docstring.",
                "embed": False,
            },
        },
    }
    rules = resolve_project_rules(config, tmp_path)
    assert [rule.name for rule in rules] == ["house-style"]
    assert rules[0].content == "Every public function gets a docstring.\n"
    assert rules[0].origin == "text"
    assert rules[0].options == {"embed": False}


def test_resolve_source_and_path_alias(tmp_path):
    source = tmp_path / "docs" / "team" / "api-conventions.md"
    _write(source, "# API conventions\n\nUse nouns for resources.\n")

    by_source = resolve_project_rules(
        {"rules": {"api-source": {"source": "docs/team/api-conventions.md"}}}, tmp_path,
    )
    by_path = resolve_project_rules(
        {"rules": {"api-path": {"path": "docs/team/api-conventions.md"}}}, tmp_path,
    )

    expected = source.read_text(encoding="utf-8")
    assert by_source[0].content == expected
    assert by_path[0].content == expected
    assert by_source[0].origin == "source:docs/team/api-conventions.md"
    assert by_path[0].origin == "path:docs/team/api-conventions.md"


def test_resolve_sorted_by_name(tmp_path):
    # YAML mapping order is b, a -- resolution must be name-sorted so two syncs
    # are byte-identical (F-14).
    config = {"rules": {
        "b-rule": {"text": "B\n"},
        "a-rule": {"text": "A\n"},
    }}
    assert [rule.name for rule in resolve_project_rules(config, tmp_path)] == [
        "a-rule", "b-rule",
    ]


def test_resolve_adds_final_newline(tmp_path):
    _write(tmp_path / "docs" / "no-newline.md", "# No newline")

    rules = resolve_project_rules({"rules": {
        "inline": {"text": "No newline"},
        "inline-done": {"text": "Already\n"},
        "from-file": {"source": "docs/no-newline.md"},
    }}, tmp_path)

    by_name = {rule.name: rule.content for rule in rules}
    assert by_name["inline"] == "No newline\n"
    assert by_name["inline-done"] == "Already\n"
    assert by_name["from-file"] == "# No newline\n"


def test_resolve_strips_bom_with_warning(tmp_path, caplog):
    _write(tmp_path / "docs" / "bom.md", "\ufeff# BOM rule\n\nBody.\n")

    with caplog.at_level("WARNING"):
        rules = resolve_project_rules(
            {"rules": {"bom-rule": {"source": "docs/bom.md"}}}, tmp_path,
        )

    assert rules[0].content == "# BOM rule\n\nBody.\n"
    assert any(
        "bom-rule" in record.message for record in caplog.records
    ), "BOM strip must warn and name the rule"
