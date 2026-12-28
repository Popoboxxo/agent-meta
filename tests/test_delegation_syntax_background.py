"""#1414 / IC-1414: ``subagent-background`` capability flag gates the
background-dispatch paragraph of the orchestrator template (AC-1414-1/-2).

Provider-agnostic: the gate is the capability flag, never a provider name.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import re
import yaml

from scripts.lib.agent_sync import _build_provider_vars
from scripts.lib.delegation_syntax import DelegationSyntaxEngine
from scripts.lib.log import SyncLog
from scripts.lib.variables import strip_inactive_conditional_blocks, substitute

_ROOT = Path(__file__).resolve().parent.parent
_BASE = {
    "SE_ENABLED": "false",
    "VALIDATOR_ENABLED": "true",
    "KNOWLEDGE_ENGINE_ENABLED": "false",
    "DEVELOPER_TIERS_ENABLED": "false",
}
_MARKER = "Background-Dispatch (issue #1414)"
_FORBIDDEN = re.compile(
    r"BARRIER:?\s*automatisch|erst\s+wenn\s+alle\s+(?:Tasks\s+)?fertig|"
    r"dispatch\s+blocking|KEINE\s+Completion-Notification|"
    r"run_in_background:\s*false`\s+daher",
    re.IGNORECASE,
)


def _capabilities() -> dict:
    data = yaml.safe_load(
        (_ROOT / "config" / "provider-capabilities.yaml").read_text(encoding="utf-8")
    )
    return data.get("capabilities", data)


def _render(provider: str, flag_value: bool | str | None = None, monkeypatch=None) -> str:
    template = (_ROOT / "agents" / "1-generic" / "orchestrator.md").read_text(
        encoding="utf-8"
    )
    if flag_value is not None:
        orig = DelegationSyntaxEngine.get_capabilities

        def patched(self, prov):
            caps = dict(orig(self, prov))
            if isinstance(flag_value, bool):
                caps["subagent-background"] = "always" if flag_value else "never"
            else:
                caps["subagent-background"] = flag_value
            return caps

        monkeypatch.setattr(DelegationSyntaxEngine, "get_capabilities", patched)
    merged = _build_provider_vars(
        {}, provider, dict(_BASE), _ROOT, active_set=frozenset()
    )
    rendered = substitute(template, merged, "test", SyncLog())
    return strip_inactive_conditional_blocks(rendered, merged)


def test_opencode_declares_always_background():
    assert _capabilities()["Opencode"]["subagent-background"] == "always"


def test_claude_declares_default_background():
    caps = _capabilities()["Claude"]
    assert caps["subagent-background"] == "default"
    assert caps["fanout_mechanism"] == "background-report"
    assert caps["barrier_collect"] is False


def test_flag_values_are_restricted():
    for provider, caps in _capabilities().items():
        if isinstance(caps, dict) and "subagent-background" in caps:
            assert caps["subagent-background"] in ("always", "default", "never"), provider


def test_provider_vars_resolve_flag_fail_safe(tmp_path):
    merged = _build_provider_vars({}, "NotAProvider", {}, tmp_path, active_set=frozenset())
    assert merged["SUBAGENT_BACKGROUND_ALWAYS"] == "false"
    assert merged["SUBAGENT_BACKGROUND_DISPATCH"] == "false"
    assert merged["SUBAGENT_BACKGROUND_SINGLE_SHOT"] == "false"


def test_always_renders_wait_for_reports_paragraph(monkeypatch):
    rendered = _render("Opencode", True, monkeypatch)
    assert _MARKER in rendered
    assert "SUBAGENT_BACKGROUND_ALWAYS" not in rendered
    assert not _FORBIDDEN.search(rendered)


def test_never_leaves_text_unchanged(monkeypatch):
    rendered = _render("Opencode", False, monkeypatch)
    assert _MARKER not in rendered
    assert "SUBAGENT_BACKGROUND_ALWAYS" not in rendered
    assert "{{#if" not in rendered


def _providers_without_flag():
    return sorted(
        p for p, e in _capabilities().items()
        if isinstance(e, dict) and "subagent-background" not in e
    )


@pytest.mark.parametrize("provider", _providers_without_flag())
def test_provider_without_flag_text_unchanged(provider):
    """Without the flag the render equals the template with the gate forced
    closed: no background paragraph, original sync-contract/wait text kept."""
    rendered = _render(provider)
    assert _MARKER not in rendered
    assert "Sync-Call-Vertrag (issue #506)" in rendered
    assert "a synchronous tool call IS the hard interrupt (#265)" in rendered
    assert "{{#unless" not in rendered and "{{/unless}}" not in rendered


def test_always_drops_contradicting_sync_rules(monkeypatch):
    rendered = _render("Opencode", True, monkeypatch)
    assert "Sync-Call-Vertrag (issue #506)" not in rendered
    assert "a synchronous tool call IS the hard interrupt" not in rendered
    assert '<background-result kind="subagent">' in rendered


def test_always_barrier_steps_use_report_wording(monkeypatch):
    """Issue #1426 F4: the §7 BARRIER steps must not describe the foreground
    model (tool responses) on a background-dispatch provider — the section
    contradicted its own header two lines apart."""
    rendered = _render("Opencode", True, monkeypatch)
    section = rendered[rendered.index("## 7. BARRIER protocol"):rendered.index("## 8.")]
    steps = "\n".join(
        line for line in section.splitlines() if re.match(r"^\d+\. ", line)
    )
    assert "tool response" not in steps, steps
    assert "Capture each worker report as it arrives" in steps
    assert "N distinct reports" in steps
    assert "A worker that ends without its report" in steps


def test_never_barrier_steps_keep_foreground_wording(monkeypatch):
    """The ``{{else}}`` branch stays byte-identical: a foreground provider keeps
    the tool-response formulation verbatim."""
    rendered = _render("Opencode", False, monkeypatch)
    section = rendered[rendered.index("## 7. BARRIER protocol"):rendered.index("## 8.")]
    steps = "\n".join(
        line for line in section.splitlines() if re.match(r"^\d+\. ", line)
    )
    assert "1. Capture each tool response as it arrives" in steps
    assert "only after exactly N tool responses" in steps
    assert "(empty or missing response)" in steps


def test_opencode_delegation_syntax_text_has_no_barrier_claim():
    data = yaml.safe_load(
        (_ROOT / "config" / "delegation-syntax.yaml").read_text(encoding="utf-8")
    )
    block = data["delegation_syntax"]["Opencode"]
    text = yaml.safe_dump(block, allow_unicode=True)
    assert not _FORBIDDEN.search(text)
    assert "Ergebnisse als Array" not in text
    assert "Reports abwarten" in text


def test_rendered_opencode_orchestrator_has_no_banned_phrases():
    rendered = _render("Opencode")
    assert not _FORBIDDEN.search(rendered)
    assert _MARKER in rendered


def test_no_provider_name_branch_in_gate():
    src = (_ROOT / "scripts" / "lib" / "agent_sync.py").read_text(encoding="utf-8")
    for name in (
        "SUBAGENT_BACKGROUND_ALWAYS",
        "SUBAGENT_BACKGROUND_DISPATCH",
        "SUBAGENT_BACKGROUND_SINGLE_SHOT",
    ):
        start = src.index(f"'{name}':")
        expr = src[start:src.index("),", start) + 2]
        assert "'subagent-background'" in expr
        assert not re.search(r"Opencode|Claude|provider\s*==|provider\s+in\s", expr)


def test_default_background_suppresses_sync_contract_and_run_in_background(monkeypatch):
    """#1723 Claude/default: background dispatch, but no blocking/sync-barrier contract."""
    rendered = _render("Claude", "default", monkeypatch)
    assert "Sync-Call-Vertrag (issue #506)" not in rendered
    assert "run_in_background: false" not in rendered
    assert "a synchronous tool call IS the hard interrupt" not in rendered
    assert _MARKER not in rendered  # ALWAYS-only marker/paragraph


def test_default_background_single_shot_handback_rule(monkeypatch):
    rendered = _render("Claude", "default", monkeypatch)
    low = rendered.lower()
    assert "subagenthandback" in low
    assert "exactly once" in low or "einmal" in low
    assert "no interim" in low or "kein" in low
    # single-shot: no waiting handback contract and no background-result format claim
    assert "HANDOFF_STATE: waiting" not in rendered
    assert '<background-result kind="subagent">' not in rendered
    assert "waiting handback" not in low


def test_default_background_reports_arrive_later_wording(monkeypatch):
    rendered = _render("Claude", "default", monkeypatch)
    section = rendered[rendered.index("## 7. BARRIER protocol"):rendered.index("## 8.")]
    assert '<background-result kind="subagent">' not in section
    # no sync tool-response wording in the numbered steps
    steps = "\n".join(
        line for line in section.splitlines() if re.match(r"^\d+\. ", line)
    )
    assert "tool response" not in steps.lower()
    assert "capture each worker report" in steps.lower() or "worker report" in steps.lower()


def test_always_still_has_waiting_handback_and_background_result(monkeypatch):
    rendered = _render("Opencode", True, monkeypatch)
    assert "HANDOFF_STATE: waiting" in rendered
    assert '<background-result kind="subagent">' in rendered
    assert "Sync-Call-Vertrag (issue #506)" not in rendered
