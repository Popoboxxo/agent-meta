"""Issue #1690 AC3 + AC4: manager prompt below the soft cap; re-test (a) and (j).

AC3 — soft cap definition: ``agents/1-generic/template-auditor.md`` §3.9 and
``scripts/lib/consistency/template_size.py`` define the role-template soft cap
as ``MAX_TEMPLATE_LINES = 300`` lines and ``MAX_TEMPLATE_BYTES = 20 * 1024``
bytes. ``scripts/consistency-check.py`` emits a WARNING per exceeded cap
(``templates.size-lines`` / ``templates.size-bytes``). The token-budget check
``context.over-soft-cap`` is about the generated context entry file
(AGENTS.md/CLAUDE.md) and is not the cap for an agent template.

AC3 — progressive disclosure: the full procedural detail moved from the prompt
to ``docs/guides/agent-meta-manager-playbook.md``; the prompt keeps decision
rules, safety gates, the topic index (§19) and an explicit read pointer.

AC4 — re-test of the two audit questions that were only partly correct:

(a) "dod-push-check aktivieren"
    Expected answer: set ``hooks.dod-push-check.enabled: true`` in
    ``.meta-config/project.yaml`` (two-gate: hook source in
    ``hooks/1-generic/`` exists + enabled), then re-sync. The push gate reads
    its test command from env ``AGENT_META_TEST_COMMAND`` first, then
    ``variables.TEST_COMMAND`` in project.yaml (read by YAML parse — in this
    repository it IS set, ``python3 scripts/sync.py --validate``; the earlier
    "kein variables.TEST_COMMAND" answer came from a grep miss). Source:
    ``docs/guides/features/hooks.md``.

(j) ``ROUTING_DETAILS_PATH``
    Expected answer: a sync-time render placeholder (not a project.yaml key)
    resolved by ``resolve_routing_detail_path`` (provider
    ``routing_detail_file`` or the sibling ``routing-details.md`` of
    ``agents_dir``, e.g. ``.claude/routing-details.md``); supplied by
    ``agent_sync``, ``rules.provider_detail_path_vars`` and the context
    renderer; consumed by the ``rules/1-generic/use-orchestrator.md``
    main-chat pointer line. Source: framework code, not an audit document.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from lib.consistency.template_size import (
    MAX_TEMPLATE_BYTES,
    MAX_TEMPLATE_LINES,
    check_template_size,
)
from lib.intent_routing import resolve_routing_detail_path
from lib.providers import load_providers_config

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "agents" / "1-generic" / "agent-meta-manager.md"
PLAYBOOK = ROOT / "docs" / "guides" / "agent-meta-manager-playbook.md"
HOOKS_DOC = ROOT / "docs" / "guides" / "features" / "hooks.md"
RULES_DIR = ROOT / "rules" / "1-generic"


def _template() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def test_ac3_manager_template_below_template_soft_cap():
    content = _template()
    lines = len(content.splitlines())
    size = len(content.encode("utf-8"))
    assert lines <= MAX_TEMPLATE_LINES, (
        f"agent-meta-manager.md is {lines} lines, soft cap is {MAX_TEMPLATE_LINES}"
    )
    assert size <= MAX_TEMPLATE_BYTES, (
        f"agent-meta-manager.md is {size} bytes, soft cap is {MAX_TEMPLATE_BYTES}"
    )
    findings = [
        f for f in check_template_size(ROOT)
        if "agent-meta-manager.md" in str(getattr(f, "file", ""))
    ]
    assert findings == [], findings


def test_ac3_playbook_reference_and_moved_detail():
    template = _template()
    assert (
        "{{AGENT_META_REL_PATH}}docs/guides/agent-meta-manager-playbook.md"
        in template
    )
    assert PLAYBOOK.is_file(), "progressive-disclosure playbook is missing"
    playbook = PLAYBOOK.read_text(encoding="utf-8")
    for needle in (
        "## 1. Determine status",
        "## 4. Upgrade",
        "## 5. Update",
        "## 8b. Model blast modes",
        "## 10f. Runtime-Gate",
        "## 14. Release conventions",
        "## 18. Test environments",
        "--adopt-upstream",
        "--restore",
        "--prune-sync-backups",
        "--validate-se",
        "knowledge-engine",
    ):
        assert needle in playbook, f"moved detail missing from playbook: {needle}"


def test_ac4_question_a_dod_push_check_answerable_from_prompt_and_index():
    template = _template()
    hooks_doc = HOOKS_DOC.read_text(encoding="utf-8")

    # Prompt names the authority and the YAML-parse rule (no grep claims).
    assert "docs/guides/features/hooks.md" in template
    assert "hooks.<name>.enabled" in template
    assert "YAML parse" in template
    assert re.search(r"never (?:by|from) grep|never\W+by grep", template, re.I)

    # Prompt + hooks index carry the concrete answer tokens.
    assert "hooks.dod-push-check.enabled" in template
    assert "AGENT_META_TEST_COMMAND" in template
    assert "variables.TEST_COMMAND" in template
    assert '"dod-push-check"' in hooks_doc and '"enabled": true' in hooks_doc
    assert "AGENT_META_TEST_COMMAND" in hooks_doc
    assert "variables.TEST_COMMAND" in hooks_doc

    # Re-test evidence: YAML parse of the real project config shows
    # variables.TEST_COMMAND is set (the original false claim was a grep miss).
    config = yaml.safe_load((ROOT / ".meta-config" / "project.yaml").read_text(encoding="utf-8"))
    assert config["variables"]["TEST_COMMAND"]


def test_ac4_question_j_routing_details_path_answerable_from_prompt():
    template = _template()
    for needle in (
        "ROUTING_DETAILS_PATH",
        "resolve_routing_detail_path",
        "routing-details.md",
        "use-orchestrator.md",
        "not a project.yaml key",
    ):
        assert needle in template, f"prompt lacks the verified answer token: {needle}"
    assert "run NO `sync.py`" in template or "no `sync.py`" in template.lower()

    # Framework-code evidence: resolve the placeholder from real provider data.
    provider_config = load_providers_config(ROOT)
    for provider in ("Claude", "Opencode"):
        pc = provider_config[provider]
        expected = str(Path(pc["agents_dir"]).parent / "routing-details.md")
        assert resolve_routing_detail_path(pc, provider) == expected

    rule = (RULES_DIR / "use-orchestrator.md").read_text(encoding="utf-8")
    assert "{{ROUTING_DETAILS_PATH}}" in rule
    consumers = sorted(
        p.name for p in RULES_DIR.glob("*.md")
        if "ROUTING_DETAILS_PATH" in p.read_text(encoding="utf-8")
    )
    assert consumers == ["use-orchestrator.md"]
