"""#1176 IC-1/IC-3/IC-4: orchestrator waiting-handback contract.

Template render assertions (background vs foreground) for the report-state
contract and the BARRIER non-count rule, plus unit tests for the pure
classifier in ``scripts/lib/handback.py`` (re-exported from
``scripts/lib/orchestration.py``, IC-2 truth table).

No LLM, no network, no file I/O in the classifier.

Run: python3 -m pytest tests/test_orchestrator_handback_contract.py -q
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lib.agent_sync import _build_provider_vars
from scripts.lib.handback import (
    HANDOFF_STATE_FINAL,
    HANDOFF_STATE_WAITING,
    HandbackVerdict,
    classify_handback,
    parse_handback_state,
)
from scripts.lib.log import SyncLog
from scripts.lib.variables import strip_inactive_conditional_blocks, substitute

_ROOT = Path(__file__).resolve().parent.parent
_BASE = {
    "SE_ENABLED": "false",
    "VALIDATOR_ENABLED": "true",
    "KNOWLEDGE_ENGINE_ENABLED": "false",
    "DEVELOPER_TIERS_ENABLED": "false",
}
#: Capability ``subagent-background: always`` (the only background provider).
_BACKGROUND_PROVIDER = "Opencode"
#: No ``subagent-background`` capability -> foreground/blocking dispatch.
_FOREGROUND_PROVIDER = "Codex"

#: Foreground text that must survive verbatim (AC-1176-2): the #506 sync-call
#: contract, the platform note and the wait-strategy else branch.
_FOREGROUND_GOLDEN = (
    "**Sync-Call-Vertrag (issue #506):** Bei synchronen Calls "
    "(`run_in_background: false`) endet der Worker-Turn mit dem vollständigen "
    "Endergebnis — nie mit einem 'waiting'-Platzhalter (abgesichert durch den "
    "Background-Process Guard der Worker-Templates). Der Orchestrator erwartet "
    "KEINE Completion-Notification nach Turn-Ende. Langlaufende Übergaben → "
    "asynchroner Call (`run_in_background: true`); dessen Ergebnis kommt als "
    "Completion-Notification.",
    "**Hinweis (laut Plattform-Doku, in diesem Repo nicht verifiziert):** "
    "Subagenten können je nach Harness standardmäßig im Hintergrund starten — "
    "für den Sync-Vertrag `run_in_background: false` daher immer explizit setzen.",
    "a synchronous tool call IS the hard interrupt (#265) — dispatch blocking; "
    "collect `run_in_background: true` results before handback, never end your "
    "turn with one pending.",
)

#: The impossible pre-#1176 instructions that the waiting contract replaces.
_IMPOSSIBLE_TURN_WORDING = (
    "OHNE finalen Hand-back",
    "status-only turn without handback",
    "Der Hand-back-Vertrag bleibt unverändert.",
)


def _render(provider: str) -> str:
    """Template through the provider seam, conditionals stripped."""
    template = (_ROOT / "agents" / "1-generic" / "orchestrator.md").read_text(
        encoding="utf-8"
    )
    merged = _build_provider_vars({}, provider, dict(_BASE), _ROOT, active_set=frozenset())
    rendered = substitute(template, merged, "test", SyncLog())
    return strip_inactive_conditional_blocks(rendered, merged)


def _section(text: str, start: str, end: str) -> str:
    return text[text.index(start):text.index(end)]


# ---------------------------------------------------------------------------
# IC-1 / IC-3 / IC-5 / AC-1176-1/-2/-4/-6/-8: template render contract
# ---------------------------------------------------------------------------

def test_background_render_contains_report_state_contract():
    """AC-1176-1: IC-1 literal fields in the background render."""
    rendered = _render(_BACKGROUND_PROVIDER)
    assert "HANDOFF_STATE: waiting | final" in rendered
    assert "PENDING_REPORTS: <n>" in rendered
    assert "PENDING: <worker-1>, <worker-2>" in rendered
    assert "LEDGER: <path> (n open)" in rendered
    # Final condition (IC-1).
    assert "`final` is invalid while `PENDING_REPORTS > 0`" in rendered
    # AC-1176-8: no invented result, no claimed barrier.
    assert "never invent a result, never claim a barrier" in rendered


def test_background_render_keeps_plan_status_final_only():
    rendered = _render(_BACKGROUND_PROVIDER)
    assert (
        "`PLAN_STATUS` and the direct-answer contract (`STATUS: done · ...`) "
        "are allowed only in the final form." in rendered
    )


def test_foreground_render_has_no_report_state_contract():
    """AC-1176-2: no waiting-handback markers for providers without the flag."""
    rendered = _render(_FOREGROUND_PROVIDER)
    for marker in (
        "HANDOFF_STATE",
        "PENDING_REPORTS",
        "Hand-back state (background dispatch",
        "waiting handback",
    ):
        assert marker not in rendered, marker
    assert "{{#if" not in rendered and "{{#unless" not in rendered
    assert "{{/if}}" not in rendered and "{{/unless}}" not in rendered


def test_foreground_render_keeps_legacy_text_verbatim():
    """AC-1176-2: the foreground paragraphs are byte-identical to before."""
    rendered = _render(_FOREGROUND_PROVIDER)
    for golden in _FOREGROUND_GOLDEN:
        assert golden in rendered, golden


def test_background_barrier_counts_only_terminal_reports():
    """AC-1176-4: step 3 counts terminal reports; waiting is not a barrier entry."""
    section = _section(
        _render(_BACKGROUND_PROVIDER), "## 7. BARRIER protocol", "## 8."
    )
    assert "only **terminal** reports count" in section
    assert "a `HANDOFF_STATE: waiting` report is NOT terminal" in section
    assert "status-table row to `in_progress`" in section
    assert "no barrier entry" in section


def test_background_barrier_escalates_handback_violations():
    """AC-1176-5: a final report with a violation is never merged as success."""
    section = _section(
        _render(_BACKGROUND_PROVIDER), "## 7. BARRIER protocol", "## 8."
    )
    for violation in (
        "final-with-pending",
        "final-with-open-ledger",
        "orphan-pending",
        "ambiguous-state",
    ):
        assert violation in section, violation
    assert "ERROR to `main_chat`" in section
    assert "re-dispatch at most once" in section


def test_background_render_drops_impossible_no_handback_turn():
    """AC-1176-6: no handback-free turn instruction survives the background render."""
    rendered = _render(_BACKGROUND_PROVIDER)
    for stale in _IMPOSSIBLE_TURN_WORDING:
        assert stale not in rendered, stale
    # IC-5 replacement: the turn ends WITH a waiting handback, never without a report.
    assert "Waiting-Handback (Status, offene Reports) — nicht ohne Report" in rendered


def test_step_6_missing_report_stays_failed_in_both_renders():
    """AC-1176-7: step 6 (no report = failed) is unchanged."""
    background = _section(
        _render(_BACKGROUND_PROVIDER), "## 7. BARRIER protocol", "## 8."
    )
    assert (
        "A worker that ends without its report counts as `status: failed`"
        in background
    )
    foreground = _section(
        _render(_FOREGROUND_PROVIDER), "## 7. BARRIER protocol", "## 8."
    )
    assert (
        "A worker run that ends without its STATUS/RESULT report (empty or "
        "missing response) counts as `status: failed`" in foreground
    )


# ---------------------------------------------------------------------------
# IC-2 / AC-1176-3: classifier truth table (pure, no LLM, no network)
# ---------------------------------------------------------------------------

_TRUTH_TABLE = (
    # Spec IC-2 table ------------------------------------------------------
    pytest.param(
        "HANDOFF_STATE: waiting\nPENDING_REPORTS: 3", None,
        "waiting", 3, None, id="waiting-pending-3",
    ),
    pytest.param(
        "HANDOFF_STATE: final\nPENDING_REPORTS: 0", None,
        "final", 0, None, id="final-pending-0-ledger-none",
    ),
    pytest.param(
        "HANDOFF_STATE: final\nPENDING_REPORTS: 0", 0,
        "final", 0, None, id="final-pending-0-ledger-0",
    ),
    pytest.param(
        "HANDOFF_STATE: final\nPENDING_REPORTS: 2", None,
        "final", 2, "final-with-pending", id="final-pending-2",
    ),
    pytest.param(
        "HANDOFF_STATE: final\nPENDING_REPORTS: 0", 1,
        "final", 0, "final-with-open-ledger", id="final-ledger-1",
    ),
    pytest.param(
        "HANDOFF_STATE: final\nPENDING_REPORTS: 0\nPLAN_STATUS: blocked", None,
        "final", 0, None, id="final-blocked",
    ),
    pytest.param(
        "STATUS: done · RESULT: x · ARTIFACTS: none", None,
        "legacy", 0, None, id="no-marker",
    ),
    pytest.param(
        "PENDING_REPORTS: 2", None,
        "legacy", 2, "orphan-pending", id="pending-without-state",
    ),
    # Edge cases -----------------------------------------------------------
    pytest.param("", None, "legacy", 0, None, id="empty-report"),
    # Deliberate tolerance (OQ-6): waiting with PENDING_REPORTS absent or 0 is
    # accepted — the classifier does not judge progress, the parent does.
    pytest.param(
        "HANDOFF_STATE: waiting\nPENDING_REPORTS: 0", None,
        "waiting", 0, None, id="waiting-pending-0",
    ),
    pytest.param(
        "HANDOFF_STATE: final", None,
        "final", 0, None, id="final-without-pending-line",
    ),
    pytest.param(
        "HANDOFF_STATE: waiting\nHANDOFF_STATE: final", None,
        "waiting", 0, "ambiguous-state", id="ambiguous-first-wins",
    ),
    pytest.param(
        "HANDOFF_STATE: final\nHANDOFF_STATE: waiting\nPENDING_REPORTS: 2", None,
        "final", 2, "final-with-pending", id="ambiguous-final-with-pending",
    ),
    pytest.param(
        "HANDOFF_STATE: waiting\nHANDOFF_STATE: waiting", None,
        "waiting", 0, None, id="repeated-identical-state-not-ambiguous",
    ),
    pytest.param(
        "  handoff_state :   WAITING  \n  pending_reports : 4", None,
        "waiting", 4, None, id="tolerant-whitespace-case",
    ),
)


@pytest.mark.parametrize(
    ("report", "ledger", "expected_state", "expected_pending", "expected_violation"),
    _TRUTH_TABLE,
)
def test_ic2_truth_table(
    report, ledger, expected_state, expected_pending, expected_violation
):
    verdict = classify_handback(report, ledger_open_tasks=ledger)
    assert verdict == HandbackVerdict(
        state=expected_state,
        pending_reports=expected_pending,
        violation=expected_violation,
    )


def test_negative_fixture_final_with_pending_reports():
    """IC-4 canary: a final report claiming 2 open worker reports is rejected."""
    verdict = classify_handback("HANDOFF_STATE: final\nPENDING_REPORTS: 2\nSUMMARY: done")
    assert verdict.state == "final"
    assert verdict.pending_reports == 2
    assert verdict.violation == "final-with-pending"


def test_ledger_violation_uses_caller_count():
    """AC-1176-9: the caller reads and counts the ledger; the helper only classifies."""
    report = (
        "HANDOFF_STATE: final\nPENDING_REPORTS: 0\n"
        "LEDGER: docs/plans/plan-x.md (2 open)"
    )
    assert classify_handback(report, ledger_open_tasks=2).violation == "final-with-open-ledger"
    assert classify_handback(report, ledger_open_tasks=0).violation is None
    # No count passed = no file I/O here: the ledger cannot be judged.
    assert classify_handback(report).violation is None


def test_legacy_report_keeps_todays_final_semantics():
    """AC-1176-7 / IC-6: marker-less worker reports behave exactly as before."""
    verdict = classify_handback("STATUS: done\nRESULT: implemented\nARTIFACTS: none")
    assert verdict == HandbackVerdict(state="legacy", pending_reports=0, violation=None)


def test_legacy_report_with_contradictory_states_is_ambiguous():
    verdict = classify_handback(
        "HANDOFF_STATE: waiting-ish\nHANDOFF_STATE: final-ish"
    )
    assert verdict == HandbackVerdict(
        state="legacy", pending_reports=0, violation="ambiguous-state"
    )


def test_legacy_ambiguous_state_prefers_orphan_pending():
    verdict = classify_handback(
        "HANDOFF_STATE: waiting-ish\nHANDOFF_STATE: final-ish\nPENDING_REPORTS: 2"
    )
    assert verdict == HandbackVerdict(
        state="legacy", pending_reports=2, violation="orphan-pending"
    )


def test_blocked_does_not_mask_pending_workers():
    """IC-1: blocked stays terminal, but final is invalid while reports are open."""
    verdict = classify_handback(
        "HANDOFF_STATE: final\nPENDING_REPORTS: 1\nPLAN_STATUS: blocked"
    )
    assert verdict.state == "final"
    assert verdict.violation == "final-with-pending"


def test_first_state_line_wins():
    state, _ = parse_handback_state("HANDOFF_STATE: waiting\nHANDOFF_STATE: final")
    assert state == HANDOFF_STATE_WAITING
    state, _ = parse_handback_state("HANDOFF_STATE: final\nHANDOFF_STATE: waiting")
    assert state == HANDOFF_STATE_FINAL


@pytest.mark.parametrize(
    "report",
    [
        "",
        "HANDOFF_STATE",
        "HANDOFF_STATE:",
        "HANDOFF_STATE: done",
        "PENDING_REPORTS: many",
        "PENDING_REPORTS: -3",
        "HANDOFF_STATE: final\nPENDING_REPORTS: -3",
        "\x00 not a report \n" * 200,
    ],
)
def test_parser_never_raises(report):
    """IC-2: tolerant parser — malformed input degrades, it never raises."""
    state, pending = parse_handback_state(report)
    assert state in (None, HANDOFF_STATE_WAITING, HANDOFF_STATE_FINAL)
    assert pending >= 0
    verdict = classify_handback(report)
    assert verdict.state in ("waiting", "final", "legacy")


@pytest.mark.parametrize(
    "unknown_state", ["done", "stalled", "waiting-ish", "ERROR"]
)
def test_unknown_state_value_degrades_to_legacy(unknown_state):
    """OQ-9: a present but unrecognized HANDOFF_STATE degrades to legacy.

    Deliberate, not an accident: the tolerant parser never raises, and an
    unknown value is not a spec'd violation. The report keeps the pre-#1176
    (terminal) semantics instead of being lost.
    """
    report = f"HANDOFF_STATE: {unknown_state}"
    assert parse_handback_state(report) == (None, 0)
    assert classify_handback(report) == HandbackVerdict(
        state="legacy", pending_reports=0, violation=None
    )


def test_helpers_are_reexported_from_orchestration():
    """The documented import path (IC-2: scripts/lib/orchestration.py) works."""
    from scripts.lib import orchestration

    assert orchestration.classify_handback is classify_handback
    assert orchestration.parse_handback_state is parse_handback_state
    assert orchestration.HandbackVerdict is HandbackVerdict
    for name in (
        "HANDOFF_STATE_WAITING",
        "HANDOFF_STATE_FINAL",
        "HandbackVerdict",
        "classify_handback",
        "parse_handback_state",
    ):
        assert name in orchestration.__all__, name
