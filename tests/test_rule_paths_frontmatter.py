"""Path-scoped rules via ``paths:`` frontmatter (issue #1532).

Split from #1419 (audit finding 12). Claude Code loads a rule with ``paths``
frontmatter only when a matching file is read/written/edited; a rule without
it is loaded at launch (https://code.claude.com/docs/en/memory, retrieved
2026-11-30).

Contract under test:

1. Data invariant: every registered provider declares ``rule-paths-frontmatter``
   as a boolean and it defaults to ``false`` (opt-in, byte-identical default).
2. Generator: with the flag off the rule file is byte-identical (no ``paths:``);
   with the flag on, a rule with a declared glob list gains exactly that
   frontmatter -- driven by capability data, never a provider-name branch.
   Non-bool values never enable it; a ``channel: skill`` rule gets no
   ``paths:`` in its SKILL.md; a source-declared ``paths`` is never duplicated.
3. Validation: malformed ``rule-paths`` data / ``paths`` overrides are hard
   errors, the shipped data is clean.

Run: python3 -m pytest tests/test_rule_paths_frontmatter.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.log import SyncLog  # noqa: E402
from lib.rules import (  # noqa: E402
    RULE_PATHS_CAPABILITY,
    resolve_rule_paths,
    rule_paths_enabled,
    rule_paths_violations,
    sync_rules,
)

_CAPABILITIES = _REPO_ROOT / "config" / "provider-capabilities.yaml"
_RULES_DIR = ".claude/rules"
_SKILLS_DIR = ".claude/skills"
_PROVIDER = "Claude"
_PC = {
    _PROVIDER: {
        "rules_dir": _RULES_DIR,
        "skills_dir": _SKILLS_DIR,
        "capabilities": ["native-skill-channel"],
    }
}
_GLOBS = ["scripts/**", "config/**"]


def _providers() -> dict:
    with _CAPABILITIES.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["capabilities"]


# --- 1. data invariant ------------------------------------------------------


def test_every_provider_declares_the_flag_default_false():
    """Every registered provider carries the flag explicitly, default false."""
    providers = _providers()
    assert providers, "sanity: no providers in provider-capabilities.yaml"
    for name, caps in providers.items():
        assert RULE_PATHS_CAPABILITY in caps, f"{name}: missing {RULE_PATHS_CAPABILITY}"
        assert isinstance(caps[RULE_PATHS_CAPABILITY], bool), (
            f"{name}.{RULE_PATHS_CAPABILITY} must be a bool"
        )
        assert caps[RULE_PATHS_CAPABILITY] is False, (
            f"{name}.{RULE_PATHS_CAPABILITY} must default to false (opt-in, #1532)"
        )


def test_flag_documents_the_doc_url_and_retrieval_date():
    """AC-1532-1: the new flag records its doc URL and retrieval date."""
    text = _CAPABILITIES.read_text(encoding="utf-8")
    header = text.split("capabilities:", 1)[0]
    assert RULE_PATHS_CAPABILITY in header
    assert "https://code.claude.com/docs/en/memory" in header
    assert "2026-11-30" in header


# --- 2. generator ----------------------------------------------------------


def _root(tmp_path: Path, rule_paths: dict | None = None,
          presets: dict | None = None) -> Path:
    root = tmp_path / "agent-meta"
    rules = root / "rules" / "1-generic"
    rules.mkdir(parents=True)
    (rules / "sync-interface.md").write_text(
        "# Sync interface\n\nUse --dry-run first.\n", encoding="utf-8")
    (rules / "language.md").write_text(
        "# Language\n\nUser communication is German.\n", encoding="utf-8")
    (root / "config").mkdir()
    data: dict = {}
    if presets is not None:
        data["presets"] = presets
    if rule_paths is not None:
        data["rule-paths"] = rule_paths
    (root / "config" / "rules-presets.yaml").write_text(
        yaml.safe_dump(data), encoding="utf-8")
    return root


def _capability_file(root: Path, value) -> None:
    (root / "config" / "provider-capabilities.yaml").write_text(
        yaml.safe_dump({"capabilities": {_PROVIDER: {RULE_PATHS_CAPABILITY: value}}}),
        encoding="utf-8",
    )


def _sync(root: Path, project: Path) -> None:
    sync_rules(
        root, project, {}, SyncLog(), dry_run=False, variables={},
        rules_dir=_RULES_DIR, provider=_PROVIDER, provider_config=_PC,
        active_set=frozenset(),
    )


def _rule(project: Path, stem: str = "sync-interface") -> str:
    return (project / _RULES_DIR / f"{stem}.md").read_text(encoding="utf-8")


def _frontmatter(text: str) -> dict:
    assert text.startswith("---\n"), text[:80]
    block, _body = text.split("\n---", 1)
    return yaml.safe_load(block[4:]) or {}


def test_default_output_is_byte_identical(tmp_path):
    """AC-1532-2: without opt-in no `paths:` key appears."""
    root = _root(tmp_path, rule_paths={"sync-interface": _GLOBS})
    project = tmp_path / "project"

    _sync(root, project)

    assert _rule(project) == "# Sync interface\n\nUse --dry-run first.\n"


def test_non_bool_flag_never_enables(tmp_path):
    """Fail-safe: only a real bool ``true`` opts in."""
    root = _root(tmp_path, rule_paths={"sync-interface": _GLOBS})
    _capability_file(root, "true")
    project = tmp_path / "project"

    _sync(root, project)

    assert "paths:" not in _rule(project)


def test_flag_emits_paths_for_declared_rules_only(tmp_path):
    """AC-1532-3: opted in, a declared rule gains `paths:`; others do not."""
    root = _root(tmp_path, rule_paths={"sync-interface": _GLOBS})
    _capability_file(root, True)
    project = tmp_path / "project"

    _sync(root, project)

    assert _frontmatter(_rule(project))["paths"] == _GLOBS
    assert _rule(project, "language") == "# Language\n\nUser communication is German.\n"


def test_project_override_wins_over_preset_paths(tmp_path):
    root = _root(tmp_path, rule_paths={"sync-interface": _GLOBS})
    _capability_file(root, True)
    project = tmp_path / "project"
    config = {"rules": {"sync-interface": {"paths": ["docs/**"]}}}

    sync_rules(
        root, project, config, SyncLog(), dry_run=False, variables={},
        rules_dir=_RULES_DIR, provider=_PROVIDER, provider_config=_PC,
        active_set=frozenset(),
    )

    assert _frontmatter(_rule(project))["paths"] == ["docs/**"]


def test_source_declared_paths_is_not_duplicated(tmp_path):
    root = _root(tmp_path, rule_paths={"sync-interface": _GLOBS})
    _capability_file(root, True)
    (root / "rules" / "1-generic" / "sync-interface.md").write_text(
        "---\npaths:\n  - \"own/**\"\n---\n# Sync interface\n", encoding="utf-8")
    project = tmp_path / "project"

    _sync(root, project)

    text = _rule(project)
    assert text.count("paths:") == 1, text
    assert _frontmatter(text)["paths"] == ["own/**"]


def test_channel_skill_gets_no_paths_in_skill_file(tmp_path):
    root = _root(
        tmp_path,
        rule_paths={"sync-interface": _GLOBS},
        presets={"lazy": {"sync-interface": {"channel": "skill"}}},
    )
    _capability_file(root, True)
    project = tmp_path / "project"

    sync_rules(
        root, project, {"rules-preset": "lazy"}, SyncLog(), dry_run=False,
        variables={}, rules_dir=_RULES_DIR, provider=_PROVIDER,
        provider_config=_PC, active_set=frozenset(),
    )

    skill = (project / _SKILLS_DIR / "sync-interface" / "SKILL.md").read_text(
        encoding="utf-8")
    assert "paths:" not in skill


def test_flag_reader_is_strict():
    assert rule_paths_enabled({RULE_PATHS_CAPABILITY: True}) is True
    assert rule_paths_enabled({RULE_PATHS_CAPABILITY: "true"}) is False
    assert rule_paths_enabled({RULE_PATHS_CAPABILITY: 1}) is False
    assert rule_paths_enabled({}) is False
    assert rule_paths_enabled(None) is False


# --- 3. validation ---------------------------------------------------------


def test_resolve_rule_paths_ignores_invalid_entries(tmp_path):
    root = _root(tmp_path, rule_paths={
        "sync-interface": _GLOBS,
        "language": "not-a-list",
        "empty": [],
        "partial": ["ok/**", "", 3],
    })

    resolved = resolve_rule_paths(root, {})

    assert resolved["sync-interface"] == _GLOBS
    assert resolved["partial"] == ["ok/**"]
    assert "language" not in resolved and "empty" not in resolved


def test_rule_paths_violations_reports_malformed_entries(tmp_path):
    root = _root(tmp_path, rule_paths={
        "good": _GLOBS,
        "scalar": "scripts/**",
        "empty": [],
        "bad-item": ["ok/**", 7, "", "/abs/**"],
    })

    messages = rule_paths_violations(root, {})

    joined = "\n".join(messages)
    assert "good" not in joined
    assert "scalar" in joined and "list" in joined
    assert "empty" in joined
    assert "bad-item" in joined
    assert joined.count("bad-item") == 3, joined  # int, empty string, absolute


def test_rule_paths_violations_covers_project_override(tmp_path):
    root = _root(tmp_path)

    messages = rule_paths_violations(
        root, {"rules": {"my-rule": {"paths": ["ok/**", "/abs/**"]}}})

    assert len(messages) == 1 and "my-rule" in messages[0] and "/abs/**" in messages[0]


def test_rule_paths_violations_rejects_non_mapping_section(tmp_path):
    root = _root(tmp_path)
    (root / "config" / "rules-presets.yaml").write_text(
        "rule-paths: [a, b]\n", encoding="utf-8")

    messages = rule_paths_violations(root, {})

    assert messages and "mapping" in messages[0]


def test_shipped_rule_paths_data_is_valid():
    assert rule_paths_violations(_REPO_ROOT, {}) == []
    resolved = resolve_rule_paths(_REPO_ROOT, {})
    assert resolved, "sanity: shipped rule-paths section is empty"
    for stem, globs in resolved.items():
        assert globs and all(isinstance(g, str) and g for g in globs), stem


@pytest.mark.parametrize("provider", sorted(_providers()))
def test_shipped_matrix_keeps_the_default_off(provider):
    assert _providers()[provider][RULE_PATHS_CAPABILITY] is False
