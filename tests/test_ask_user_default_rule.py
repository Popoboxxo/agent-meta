"""Ask-user default rule, presets and template references (#1767).

The shared normative rule ``rules/1-generic/ask-user-default.md`` and the
shared directive snippet make the provider-native ask-user tool the default
for every user question; plain text / relay is only a one-shot fallback.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.rules import (  # noqa: E402
    load_rules_presets,
    rule_opts_lazy_channel,
)
from lib.skill_channel import resolve_skill_description  # noqa: E402

RULE = REPO_ROOT / "rules" / "1-generic" / "ask-user-default.md"
RULE_TEXT = RULE.read_text(encoding="utf-8")
SNIPPET = REPO_ROOT / "snippets" / "agents" / "ask-user-default.md"
SNIPPET_TEXT = SNIPPET.read_text(encoding="utf-8")
RULES_PRESETS = REPO_ROOT / "config" / "rules-presets.yaml"
PROVIDERS = (
    "Claude", "Opencode", "Gemini", "Continue", "Copilot",
    "Mammouth", "Codex", "ZCode", "KimiCode", "Hermes",
)


def test_rule_exists_with_normative_anchors():
    assert RULE.is_file()
    for token in (
        "native Frage-Tool",
        "Fallback",
        "genau einmal",
        "kein Retry",
        "kein Polling",
        "erfundener Tool-Aufruf",
        "header` (Pflicht, max. 12",
        "question` (max. 500",
        "2–5 `options`",
        "label` (max. 80",
        "description` (max. 200",
        "multi_select",
        "allow_free_text",
        "orchestrator.unknown-fallback.ask-user",
        "ask_user_tool",
        "Subagent",
        "headless",
    ):
        assert token in RULE_TEXT, token


def test_rule_and_snippet_have_no_provider_literals():
    for name, text in (("rule", RULE_TEXT), ("snippet", SNIPPET_TEXT)):
        for provider in PROVIDERS:
            assert not re.search(rf"(?<![\w.]){re.escape(provider)}(?!\w)", text), (
                f"{name} names provider literal {provider}"
            )


def test_rule_and_snippet_use_shared_flags():
    for name, text in (("rule", RULE_TEXT), ("snippet", SNIPPET_TEXT)):
        assert "{{ASK_USER_TOOL_NAME}}" in text
        assert "{{ASK_USER_MAX_OPTIONS}}" in text
        assert "ASK_USER_TOOL_ENABLED" in text
        assert "ASK_USER_RELAY_ENABLED" in text


def test_rule_is_referenced_by_listed_rules_and_roles():
    for rel in (
        "rules/1-generic/brainstorming-gate.md",
        "rules/1-generic/spec-plan-workflow.md",
        "rules/1-generic/lifecycle-tasks.md",
        "rules/1-generic/plan-ledger.md",
    ):
        assert "ask-user-default" in (REPO_ROOT / rel).read_text(encoding="utf-8"), rel
    for role in (
        "developer",
        "frontend-component-engineer",
        "ideation",
        "bug-feature-analyzer",
        "agent-meta-manager",
    ):
        text = (REPO_ROOT / "agents" / "1-generic" / f"{role}.md").read_text(encoding="utf-8")
        assert "{{ASK_USER_DEFAULT_BLOCK}}" in text, role


def test_default_presets_never_embed_the_rule():
    presets = load_rules_presets(REPO_ROOT)
    for preset in ("default", "minimal", "silent"):
        entry = presets[preset].get("ask-user-default")
        assert entry is not None, preset
        assert entry.get("embed") is False, preset
    lazy = presets["lazy"]["ask-user-default"]
    assert rule_opts_lazy_channel(lazy)
    description = resolve_skill_description(lazy, RULE_TEXT)
    assert description.strip()


def test_lazy_pointer_table_lists_the_rule():
    text = (REPO_ROOT / "rules" / "1-generic" / "use-lazy-rules.md").read_text(encoding="utf-8")
    assert re.search(r"^\|\s*ask-user-default\s*\|", text, re.MULTILINE)


def test_presets_yaml_still_parses_with_new_entries():
    data = yaml.safe_load(RULES_PRESETS.read_text(encoding="utf-8"))
    assert "ask-user-default" in data["presets"]["default"]
