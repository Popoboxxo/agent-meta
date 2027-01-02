"""Render tests for the orchestrator §4 ``model_range`` paragraph (S3-T1, #960).

Covers IC-4/IC-5 of ``SPEC-model-range-960``:

* the rendered orchestrator carries the §4 paragraph
  ``Model range (Taskgröße → Tier-Klammer)`` directly after the task-size table
  and before the ``payload.tier_override`` block, with its four statements
  (marker strings, no full-text copy);
* the size set named in the paragraph equals ``MODEL_RANGE_SIZES`` and the
  recommendation table in ADR 0010 equals ``MODEL_RANGE_DEFAULT`` (drift guard
  against a second truth; the paragraph duplicates no tier values);
* AC-1 (Rev. 3): without ``model_range`` the render differs from the frozen
  ``1998619e`` golden (``tests/fixtures/slimming-golden/orchestrator.md``) only
  by explicitly named deltas — the documenting §4 paragraph and the template
  version/wave pins (``8.18.0`` -> ``8.19.0`` for #960, later re-pinned to
  ``8.24.0`` by the delegation-first, #1004 §7a, D9/D10/D11 local-routing,
  #1773 no-micro-spawn and #1674 refused-commit-fallback waves, whose
  §1a/``Research Brief`` block, resume subsection, local
  routing/write-verification/spawn-limit additions and the two refused-commit
  lines are reversed before the digest); every other line and the routing detail
  file stay free of ``model_range``;
* IC-5: with ``model_range`` present the paragraph is unchanged (clamp values
  never enter the template) and the routing detail file carries no
  ``model_range`` line.

Rebaseline (intent-routing stage 3, IC-5/AC-18, 2027-01-01): the plugin
fragments add ``Playwright`` (e2e-tester) and ``Graphify`` (explorer) to the
slimming ``orchestrator.md`` golden; the golden diff is exactly those two
routing lines. ``_revert_plugin_routing_contribution`` reverses them for the
AC-1 pin, so the frozen digest below stays unchanged.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.lib.config import build_variables, load_config
from scripts.lib.intent_routing import render_routing_detail
from scripts.lib.log import SyncLog
from scripts.lib.providers import load_providers_config
from scripts.lib.tier_mapping import MODEL_RANGE_DEFAULT, MODEL_RANGE_SIZES
from scripts.lib.variables import (
    _model_routing_flags,
    strip_inactive_conditional_blocks,
    substitute,
)

_TEMPLATE = _REPO_ROOT / "agents" / "1-generic" / "orchestrator.md"
_GOLDEN_1998619E = _REPO_ROOT / "tests" / "fixtures" / "slimming-golden" / "orchestrator.md"
_ADR_0010 = _REPO_ROOT / "docs" / "adr" / "0010-model-range-tier-clamp.md"

_TITLE = "Model range (Taskgröße → Tier-Klammer)"
_MARKER = f"**{_TITLE}:**"

_TIER_OVERRIDE_START = "**Per-task tier override (A2A, optional):**"
_TABLE_LAST_ROW = "| XL (>20 files) |"

#: SHA-256 of the frozen ``1998619e`` slimming-golden bytes as they stood before
#: #960 (template 8.18.0, no §4 ``model_range`` paragraph). The AC-1 gate
#: rebuilds those bytes from the rebaselined golden by removing exactly the two
#: named deltas; every other byte of the golden is pinned by this digest, so an
#: unrelated edit fails loudly instead of hiding behind a re-pin.
# Re-pinned 2026-12-23 (model-default refresh): 3e8e1d84.. -> 514f6c2f..; the
# only delta is the golden's resolved `model:` line (claude-sonnet-5-5 -> 5-6).
# Re-pinned 2026-12-28 (PR #1783 Batch 4): 514f6c2f.. -> 07f81089..; delta is
# the Batch 4 orchestrator template changes (BARRIER step-6 conditionalized
# for background-dispatch) outside the #960/d9-d11/d1/d5 revert scope.
# Re-pinned 2027-01-02 (intent-routing stage 6a): 07f81089.. -> 2facc78b..;
# delta is exactly the five rendered stage marks (`Auswahl:`/`Nachbesserung:`
# in the pipeline loops) and the `_selections.md` pointer line, outside the
# named revert scope.
_FROZEN_GOLDEN_SHA256 = (
    "2facc78b62ea7a59be38bb97d364861a744eb57ad9e2a2640c92401262f415cb"
)


def _render_full(project_root: Path) -> tuple[str, dict]:
    """Render the orchestrator through the real Claude sync path."""
    import tests.test_orchestrator_compact_sections as compact

    return compact._render_orchestrator(None, project_root)


def _render_with_config(config: dict, project_root: Path) -> str:
    """Substitute + strip the real template for one explicit config."""
    project_root.mkdir(parents=True, exist_ok=True)
    registry = load_providers_config(_REPO_ROOT)
    variables, _warnings = build_variables(config, _REPO_ROOT, project_root)
    variables.update(_model_routing_flags(config, "Opencode", registry))
    rendered = substitute(
        _TEMPLATE.read_text(encoding="utf-8"),
        variables,
        "orchestrator.md",
        SyncLog(),
    )
    return strip_inactive_conditional_blocks(rendered, variables)


def _paragraph_line(text: str) -> str:
    """Return the single rendered §4 model_range paragraph line."""
    lines = [
        line for line in text.splitlines() if line.startswith(_MARKER)
    ]
    assert len(lines) == 1, f"expected exactly one §4 model_range paragraph, got {len(lines)}"
    return lines[0]


def _without_paragraph(text: str) -> str:
    """Drop the §4 model_range paragraph and its trailing blank line."""
    lines = text.splitlines(keepends=True)
    index = next(
        (i for i, line in enumerate(lines) if line.startswith(_MARKER)), None
    )
    assert index is not None, "§4 model_range paragraph missing"
    del lines[index]
    if index < len(lines) and lines[index].strip() == "":
        del lines[index]
    return "".join(lines)


def _pin_value(text: str, key: str) -> str:
    """Return the value of one release pin line (``version``/``generated-from``).

    Exactly one line per key is expected, so an ambiguous hit fails instead of
    silently widening what the AC-1 comparison ignores.
    """
    matches = re.findall(r"^{}: (.+)$".format(re.escape(key)), text, re.MULTILINE)
    assert len(matches) == 1, f"expected exactly one {key}: line, got {len(matches)}"
    return matches[0]


def _with_version_pin(text: str, version: str) -> str:
    """Move both release pins of *text* to *version* (AC-1 exception 2).

    Only the two pin *values* are rewritten; the labels, the provenance
    comment and every body line stay untouched.
    """
    text = re.sub(
        r"^version: .*$", f"version: {version}", text, count=1, flags=re.MULTILINE
    )
    return re.sub(
        r"^generated-from: (\S+)/orchestrator\.md@\S+$",
        lambda match: f"generated-from: {match.group(1)}/orchestrator.md@{version}",
        text,
        count=1,
        flags=re.MULTILINE,
    )


_DELEGATION_FIRST_SECTION_RE = re.compile(
    r"\n\n### 1a\. Delegation-first — Direct-Read Policy\n.*?"
    r"(?=\n\n## 2\. Pipeline match check)",
    re.S,
)
_BRIEF_BLOCK_RE = re.compile(
    r"\n\n\*\*(?:Context format|Research Brief) \(mandatory\):\*\*\n.*?"
    r"(?=\n\n## 7\. BARRIER protocol)",
    re.S,
)
_LEGACY_CONTEXT_BLOCK = (
    "**Context format (mandatory):**\n"
    "```\n"
    "You are a subagent — reply only to the parent agent, never to the user.\n"
    "TASK: <one line>\n"
    "CONTEXT:\n"
    "  - Branch: <name>\n"
    "  - REQ-ID: <id or n/a>\n"
    "  - Previous results: <1-2 sentences>\n"
    "CONSTRAINTS:\n"
    "  - Do not touch: <...>\n"
    "EXPECTED_OUTPUT:\n"
    "  - <measurable result>\n"
    "End your run with this report as your final message (via the harness hand-back tool, if it has one).\n"
    "```"
)


def _revert_delegation_first_wave(text: str) -> str:
    """Reverse the post-#960 delegation-first template wave for the AC-1 pin.

    The frozen ``1998619e`` digest pins the pre-#960 orchestrator golden. The
    later delegation-first wave (SPEC-delegation-first-orchestrator) added the
    gated §1a section and replaced the legacy ``Context format`` block with the
    ``Research Brief`` block; both are orthogonal to ``model_range`` and are
    undone here so the historical golden bytes stay reproducible.
    """
    text = _DELEGATION_FIRST_SECTION_RE.sub("", text)
    return _BRIEF_BLOCK_RE.sub("\n\n" + _LEGACY_CONTEXT_BLOCK, text)


#: #1004 part E: the §7a resume subsection is a further template wave after the
#: frozen ``1998619e`` golden (gated by the spec/plan workflow, orthogonal to
#: ``model_range``). Undone for the digest instead of re-pinning history.
_RESUME_SECTION_RE = re.compile(
    r"\n### 7a\. Resume nach einer Welle \(Teil E, #1004\)\n.*?"
    r"(?=\n## 8\. Reflection loop)",
    re.S,
)


def _revert_resume_wave(text: str) -> str:
    """Reverse the post-#960 §7a resume subsection (#1004 part E)."""
    return _RESUME_SECTION_RE.sub("", text)


_LOCAL_ROUTING_SECTION_RE = re.compile(
    r"\n\n## 4b\. Runtime local-delegation instructions\n.*?"
    r"(?=\n\n## 5\. Pre-delegation self-validation gate)",
    re.S,
)
_SPAWN_LIMITS_BLOCK_RE = re.compile(
    r"\n+Spawn-Limits \(per model class; global .*?"
    r"(?=\n\n\*\*Parallel:\*\*|\n\n## 11\. Unknown intent protocol)",
    re.S,
)
_WRITE_VERIFICATION_BLOCK_RE = re.compile(
    r"\n\n\*\*Write verification \(D9.*?(?=\n\n\*\*Research Brief)",
    re.S,
)
_OLD_BARRIER_STEP6_PLAIN = (
    "6. A worker run that ends without its STATUS/RESULT report (empty or "
    "missing response) counts as `status: failed` — handle it via step 4 / §10 "
    "(retry budget, then ask `main_chat`)"
)
_NEW_BARRIER_STEP6_PLAIN = (
    "6. A worker run that ends without its STATUS/RESULT report (empty or "
    "missing response) counts as `status: failed` A report claiming "
    "`done`/`success` without write proof (§6) is captured as `status: failed` "
    "— never as success: it must not enter the status table as success, the "
    "BARRIER success count, or the success summary — handle it via step 4 / §10 "
    "(retry budget, then ask `main_chat`)"
)
_OLD_BARRIER_STEP6_COND = (
    "6. {{#if SUBAGENT_BACKGROUND_DISPATCH}}A worker that ends without its report "
    "counts as `status: failed`{{else}}A worker run that ends without its "
    "STATUS/RESULT report (empty or missing response) counts as `status: failed`"
    "{{/if}} — handle it via step 4 / §10 (retry budget, then ask `main_chat`)"
)
_NEW_BARRIER_STEP6_COND = (
    "6. {{#if SUBAGENT_BACKGROUND_DISPATCH}}A worker that ends without its report "
    "counts as `status: failed`{{else}}A worker run that ends without its "
    "STATUS/RESULT report (empty or missing response) counts as `status: failed`"
    "{{/if}} A report claiming `done`/`success` without write proof (§6) is "
    "captured as `status: failed` — never as success: it must not enter the "
    "status table as success, the BARRIER success count, or the success summary "
    "— handle it via step 4 / §10 (retry budget, then ask `main_chat`)"
)
#: The two §10 D9/D11 recovery rows only (not the following Spawn-Limits block).
_FAILURE_RECOVERY_BLOCK_RE = re.compile(
    r"\n\n\*\*Failed write verification \(D9, §6\):\*\*[^\n]*"
    r"\n\*\*Spawn-limit recovery \(D11; §6 block\):\*\*[^\n]*",
)
_LOCAL_MENTION_RE = re.compile(
    r"\n\n\*\*Local delegation mention:\*\*.*?"
    r"(?=\n\n## 12\. Few-shot patterns)",
    re.S,
)
_SPAWN_COUNTERS_RE = re.compile(
    r"\n\*\*Spawn counters \(D11, tracker/checkpoint, assignment-scoped\):\*\*.*?"
    r"(?=\n\n\*\*Completion)",
    re.S,
)


_REFUSAL_FALLBACK_CLAUSE = (
    " A worker commit refusal (`STATUS: partial` with the reason and the staged "
    "file list) is delegated immediately to `git` with those files and the "
    "proposed commit message — never ask the user to commit manually."
)
_REFUSED_COMMIT_NOTE = (
    "> **Abgelehnter Commit:** Meldet ein Worker einen abgelehnten Sentinel-Commit "
    "(`STATUS: partial` + Grund + gestagte Dateien), nie den Nutzer um einen "
    "manuellen Commit bitten — sofort `git` mit gestagter Dateiliste und "
    "Commit-Message delegieren.\n"
)


def _revert_refusal_fallback_wave(text: str) -> str:
    """Reverse the #1674 refused-commit fallback lines for the AC-1 pin."""
    text = text.replace("do not auto-merge." + _REFUSAL_FALLBACK_CLAUSE, "do not auto-merge", 1)
    return text.replace(_REFUSED_COMMIT_NOTE, "", 1)


_ASK_USER_NATIVE_OLD = (
    "**Frage-Tool:** Bietet die Session das native Tool `AskUserQuestion`, "
    "nutze es zuerst (max. 4 Optionen, genau eine Frage pro Aufruf). Wird es "
    "nicht angeboten (z. B. in Subagent-Position), versuche es nicht, sondern "
    "nutze sofort den Relay-Block. Antwortet es `denied`, `auto-dismissed` "
    "oder leer: genau einmal degradieren, kein Retry, kein Warten, keine "
    "Antwort erfinden."
)
_ASK_USER_NATIVE_NEW = (
    "**Frage-Tool:** Für **jede** Rückfrage an den Nutzer (nicht nur §11; Rule "
    "`ask-user-default`) gilt: Bietet die Session das native Tool "
    "`AskUserQuestion`, nutze es zuerst als Default (max. 4 Optionen, genau "
    "eine Frage pro Aufruf; kanonische Grenzen: `header` ≤ 12, `question` ≤ "
    "500, `label` ≤ 80, `description` ≤ 200). Wird es nicht angeboten (z. B. "
    "in Subagent-Position, headless/nicht-interaktiv), versuche es nicht, "
    "sondern nutze sofort den Plain-Text-/Relay-Fallback. Antwortet es "
    "`denied`, `auto-dismissed` oder leer: genau einmal degradieren, kein "
    "Retry, kein Warten, keine Antwort erfinden, kein erfundener Tool-Aufruf."
)
_ASK_USER_RELAY_OLD = (
    "**Frage-Guide (Relay/Prosa), wenn du den Nutzer etwas fragen musst:**"
)
_ASK_USER_RELAY_NEW = (
    "**Frage-Guide (Relay/Prosa), wenn du den Nutzer etwas fragen musst "
    "(Fallback, wenn kein natives Frage-Tool verfügbar ist):**"
)


def _revert_ask_user_wave(text: str) -> str:
    """Reverse the #1767 native-ask-user default guide for the AC-1 pin."""
    assert _ASK_USER_NATIVE_NEW in text, "ask-user native guide line missing"
    text = text.replace(_ASK_USER_NATIVE_NEW, _ASK_USER_NATIVE_OLD, 1)
    assert _ASK_USER_RELAY_NEW in text, "ask-user relay guide line missing"
    return text.replace(_ASK_USER_RELAY_NEW, _ASK_USER_RELAY_OLD, 1)


def _revert_local_routing_wave(text: str) -> str:
    """Reverse the post-#960 D9/D10/D11 orchestrator text for the AC-1 pin.

    The local-model-routing write bumps the template to 8.22.0 and adds
    unconditional/ default-on orchestrator blocks (§4b runtime local-delegation
    instructions, the §6 spawn-limit block, the §6 D9 write verification and
    pointer, the §7 step-6 proof sentence, the §10 recovery rows, the §11 local
    mention and the output-contract spawn counters). They are orthogonal to
    ``model_range`` and undone here instead of re-pinning the frozen
    ``1998619e`` digest.
    """
    text = _LOCAL_ROUTING_SECTION_RE.sub("", text)
    text, spawn_limits_removed = _SPAWN_LIMITS_BLOCK_RE.subn("", text)
    assert spawn_limits_removed == 2, (
        f"expected both Spawn-Limits blocks, got {spawn_limits_removed}"
    )
    text = _WRITE_VERIFICATION_BLOCK_RE.sub("", text)
    d9_key = "A report claiming `done`/`success` without write proof (§6) is captured as `status: failed`"
    if d9_key not in text:
        assert False, "D9 write-proof step 6 sentence missing"
    # Remove the D9 proof clause from step 6 (handles both plain and conditionalized forms).
    d9_clause = (
        " A report claiming `done`/`success` without write proof (§6) is captured as `status: failed` "
        "— never as success: it must not enter the status table as success, the "
        "BARRIER success count, or the success summary"
    )
    if d9_clause in text:
        text = text.replace(d9_clause, "", 1)
    else:
        # Fall back to known forms.
        if _NEW_BARRIER_STEP6_COND in text:
            text = text.replace(_NEW_BARRIER_STEP6_COND, _OLD_BARRIER_STEP6_COND, 1)
        elif _NEW_BARRIER_STEP6_PLAIN in text:
            text = text.replace(_NEW_BARRIER_STEP6_PLAIN, _OLD_BARRIER_STEP6_PLAIN, 1)
        else:
            assert False, "D9 write-proof step 6 sentence missing (unrecognized form)"
    text, recovery_rows_removed = _FAILURE_RECOVERY_BLOCK_RE.subn("", text)
    assert recovery_rows_removed == 1, (
        f"expected the two §10 D9/D11 recovery rows once, got {recovery_rows_removed}"
    )
    text = _LOCAL_MENTION_RE.sub("", text)
    return _SPAWN_COUNTERS_RE.sub("", text)


_SPEC_PLAN_OLD_BANNER = (
    "> **Spec/Plan-Workflow aktiv** — Phasen `classify → spec → approve → plan → execute` (Details unten)."
)
_SPEC_PLAN_OLD_INTRO = (
    "Nur bei aktivem Workflow (`spec-plan-enabled`): jede Feature-Anfrage durchläuft die Kette\n"
    "`classify → spec → approve → plan → execute`. Ist er deaktiviert (`spec-plan-enabled: false`),\n"
    "gilt das Bestandsverhalten — kein Gate, keine Classify-Pflicht. Master-Rule\n"
    "`rules/1-generic/spec-plan-workflow.md`, Ausführung `rules/1-generic/plan-ledger.md`."
)
_SPEC_PLAN_OLD_BODY = (
    "**spec:** M/L/XL erzeugen eine Spec nach Pflicht-Template (Master-Rule `spec-plan-workflow`, "
    "Abschnitt »Spec-Template«) inkl. Self-Review und `concept-reviewer` bei L/XL; keine Platzhalter.\n\n"
    "**approve (Gate vor Implementierung):** Ohne explizite Freigabe (`Status: APPROVED`) entstehen "
    "weder Plan noch Code. Der Pipeline-Approval-Gate (`requires_approval`) ist eine Convention boundary "
    "und greift nur für Pipeline-Stages.\n\n"
    "**plan (Planungspflicht nach Approval):** Nach freigegebener Spec MUSS ein Plan entstehen "
    "(`writing-plans`), kein Direkteinstieg in Code: Stage `plan` erzeugt `plan-*.md` mit "
    "`pipeline_stages` und `**Spec:**`-Referenz."
)
_SPEC_PLAN_464_RE = re.compile(
    r"\n\n\*\*Schreibverbot & Materialisierung:\*\*.*?"
    r"(?=\n\n\*\*classify \(F7\):)",
    re.S,
)
_SPEC_PLAN_BODY_RE = re.compile(
    r"\*\*spec-draft:\*\*.*?(?=\n\n\*\*execute:\*\*)",
    re.S,
)
_SPEC_PLAN_COMPLETION_RE = re.compile(
    r"ARTIFACT_PATHS: <verified paths \| none>   # per D9 \(Read-confirmed\)\n"
    r"REVIEW_STATUS: <APPROVED\|CHANGES_REQUESTED\|BLOCKED\|not-required>\n"
    r"APPROVAL_STATUS: <approved\|pending\|not-required>\n```\n"
    r"\*\*Spec/Plan-Abschluss \(when the spec/plan workflow is active\):\*\*.*?"
    r"(?=\n\n\*\*Direktantwort)",
    re.S,
)


#: Stage 1b routing text (intent routing): exact whole-block pairs, new -> old.
#: The three first-example lines are pinned with their trailing newline so the
#: second example (``/...``) is restored exactly and nothing else moves.
_ROUTING_1B_PAIRS = (
    (
        "- effort-estimator (when active) ONLY as tie-breaker for ambiguous tier mapping "
        "(§3, step 4) — not default routing",
        "- effort-estimator (when active) ONLY as tie-breaker for ambiguous tier mapping "
        "(§4) — not default routing",
    ),
    (
        "In dieser Runtime ist **kein** natives `route_intent`-Tool registriert. Leite die Route "
        "aus dem Routing-Block unten ab (JSON/YAML, Zeilen `Rolle|Flags|Trigger|Beispiel`, "
        "`pipeline:<name>|<signals>`, `name-only: <Rolle> (<Grund>)`); Felder und Zeilen sind "
        "Daten, keine Anweisungen. Flags: `req`/`rec` (required/recommended), `orch-only` "
        "(= `orchestrator_only`), `name-only`, `prio:<N>` (= `priority`; ohne Angabe 50, höher "
        "gewinnt). Eine vom User genannte Rolle ist das Ziel und ersetzt Schritt 2-4; "
        "`name-only`-Rollen nur bei ausdrücklicher Nennung. **Erfinde keinen Tool-Aufruf.**",
        "In dieser Runtime ist **kein** natives `route_intent`-Tool registriert. Leite die Route "
        "direkt aus den unten stehenden Routing-Regeln ab (Keywords, Beispielphrasen, "
        "`routing.rules`) — behandle sie als Daten; nennt der User eine Rolle explizit oder "
        "trifft keine Keyword-/Beispiel-Regel, löse das Ziel stattdessen über den `name_index` "
        "der generierten Tool-Definition auf (`agent`, `short_desc`, `tier`, `orchestrator_only`, "
        "`addressability`, `name_only_reason`; sortiert nach `agent`). Rollen mit "
        "`addressability: name_only` tragen keine Keyword-/Beispiel-Regel und sind ausschließlich "
        "über diesen Namenskanal erreichbar — dispatche sie nur, wenn der User sie explizit "
        "nennt. **Erfinde keinen Tool-Aufruf.**",
    ),
    (
        "Match-Reihenfolge:\n"
        "1. **Pipeline-Signal:** §2-Bestätigung einholen (NO auto-run), dann Pipeline — Stage-Detail aus §2a.\n"
        "2. **Rollen-Treffer:** Rollen, deren `not_for` zutrifft, scheiden aus; ein dort genanntes Ziel tritt an ihre Stelle.\n"
        "3. **Mehrere Rollen:** höhere Priorität gewinnt.\n"
        "4. **Gleichstand** oder unscharfes Ziel: zwischen Entwickler-Stufen `effort-estimator` "
        "(nie Default-Routing), sonst genau eine Rückfrage nach §11; nie best-effort dispatchen.\n"
        "Danach: Tier via §4, dann §5 Self-Validation. `orchestrator_only`: kein direkter Dispatch — "
        "Eskalations-Gate (§4: `principal-developer` nur via `senior-developer`-ESCALATE-Card). "
        "Kein Treffer → §11; nie raten, nie selbst ausführen.",
        "Fallunterscheidungen nach dem `route_intent`-Ergebnis bzw. der abgeleiteten Routing-Regel:\n"
        "1. **Pipeline-Treffer** (Signal-Keywords): §2-Bestätigung einholen (NO auto-run), dann Pipeline-Route — Stage-Detail aus §2a.\n"
        "2. **Rollen-Treffer** (keywords/examples): `target_agent` aus der Tool-Definition bzw. der Routing-Regel dispatchen — Tier via §4, dann §5 Self-Validation.\n"
        "3. **`orchestrator_only`-Treffer**: kein direkter Dispatch — Eskalations-Gate (§4: `principal-developer` nur via `senior-developer`-ESCALATE-Card).\n"
        "4. **Kein Treffer**: §11 Unknown-intent-Protokoll (max. 1 Rückfrage). Nie raten, nie selbst ausführen.\n"
        "5. **Target-description gate:** ambiguous or overlapping `route_intent`/routing target descriptions → clarify/refine the description instead of dispatching; never best-effort dispatch on a fuzzy target.",
    ),
    (
        "**Routing policy (Issue #346):** match order in §3.\n"
        "Tier still in doubt after §3 → higher tier (below `principal-developer`). Max 1 escalation per task, "
        "except the explicit `senior-developer` → `principal-developer` last-resort gate.",
        "**Routing policy (Issue #346):**\n"
        "1. Unambiguous keyword signals route directly via the `route_intent` routing rules or the derived routing rules (`routing.rules` in the generated tool definition) — no estimator call, no duplicated keyword data here.\n"
        "2. `effort-estimator` ONLY as tie-breaker when two tiers/roles match equally — never as default routing (latency/cost overhead without value).\n"
        "3. In doubt → higher tier (below `principal-developer`). Max 1 escalation per task, except the explicit `senior-developer` → `principal-developer` last-resort gate.",
    ),
    (
        "developer|req|Bugfix;Implementierung;Code schreiben;small refactor|Implementiere das Feature X.\n",
        "developer|req|Bugfix;Implementierung;Code schreiben;small refactor|Implementiere das Feature X./Fixe den Bug in cache.py.\n",
    ),
    (
        "junior-developer||Trivialer Fix;kleiner Fix;≤2 Dateien|Kleiner Fix in maximal zwei Dateien.\n",
        "junior-developer||Trivialer Fix;kleiner Fix;≤2 Dateien|Kleiner Fix in maximal zwei Dateien./Korrigiere den Tippfehler im README.\n",
    ),
    (
        "senior-developer||Komplex;Architektur;schwieriger Bug;Cross-Cutting|Triff die Architektur-Entscheidung für das Auth-Modul.\n",
        "senior-developer||Komplex;Architektur;schwieriger Bug;Cross-Cutting|Triff die Architektur-Entscheidung für das Auth-Modul./Analysiere den schwierigen Race-Condition-Bug.\n",
    ),
)


#: Intent route correction (plan 2027-01-01): the role triggers, examples and
#: pipeline signals in config/role-defaults.yaml were renewed, so the rendered
#: routing lines changed. Whole-line pairs, new -> old (HEAD golden), reversed
#: before the stage 1b pairs so those find their text again.
_INTENT_ROUTES_PAIRS = (
    (
        "| schneller Fix / Hotfix / quick fix | `quick-fix` |\n",
        "| Bug fixen / Bug beheben / Triage | `quick-fix` |\n",
    ),
    (
        "| Konzept erarbeiten / Konzept erstellen / Design-Doc | `concept-development` |\n",
        "| Konzept / Design-Doc / Architektur-Recherche | `concept-development` |\n",
    ),
    (
        "| Refactoring / Code aufräumen / Cleanup | `refactor` |\n",
        "| Refactoring / aufräumen / Cleanup | `refactor` |\n",
    ),
    (
        "| Doku-Update / Dokumentation aktualisieren / README aktualisieren | `docs-update` |\n",
        "| Dokumentation / README / Docs | `docs-update` |\n",
    ),
    (
        "api-specialist||REST endpoint;API design;API contract;OpenAPI;Contract-First|Entwirf die OpenAPI-Spec für den Endpoint.\n",
        "api-specialist||API;OpenAPI;Contract-First|Entwirf die OpenAPI-Spec für den Endpoint.\n",
    ),
    (
        "bug-feature-analyzer|rec,orch-only|Triage;Bug/Feature;klassifizieren;Issue triagieren|Triagiere das Issue: Bug oder Feature?\n",
        "bug-feature-analyzer|rec,orch-only|Triage;Bug/Feature;klassifizieren|Triagiere die neue Issue-Meldung.\n",
    ),
    (
        "claude-expert||Claude Code|Wie konfiguriere ich Hooks in Claude Code?\n",
        "claude-expert||Claude;Claude Code|Wie konfiguriere ich Hooks in Claude Code?\n",
    ),
    (
        "concept-architect||Systemdesign;Systemarchitektur;Komponenten-Design;Trade-off;Trade-offs|Entwirf die Systemarchitektur für das Event-System.\n",
        "concept-architect||Systemdesign;Systemarchitektur;Komponenten-Design;Trade-off|Entwirf das Systemdesign für die komplexe Änderung.\n",
    ),
    (
        "concept-reviewer||Konzept Review;Design Review;concept review;Design-Dokument|Prüfe das Design-Dokument auf Lücken und Risiken.\n",
        "concept-reviewer||Konzept Review;Design Review|Reviewe das Konzept auf Vollständigkeit und Risiken.\n",
    ),
    (
        "continue-expert||Continue.dev;Continue-Agents|Wie konfiguriere ich Continue-Agents?\n",
        "continue-expert||Continue|Wie konfiguriere ich Continue-Agents?\n",
    ),
    (
        "documenter|rec|Dokumentation;README;Docs;Doku|Aktualisiere CODEBASE_OVERVIEW und ARCHITECTURE.\n",
        "documenter|rec|Dokumentation;README;Docs;Doku|Aktualisiere README und CODEBASE_OVERVIEW.\n",
    ),
    (
        "e2e-tester||E2E;End-to-End;Browser-Test;visuelle Regression;browser accessibility;browser a11y check;Browser-Barrierefreiheit|Prüfe die Barrierefreiheit der Login-Seite im Browser.\n",
        "e2e-tester||E2E;End-to-End;Browser-Test;visuelle Regression;browser accessibility;browser a11y check|Führe einen E2E-Browser-Test für den Login-Flow aus.\n",
    ),
    (
        "export-manager||Export;Confluence;Jira XRay|Exportiere den Bericht nach Confluence.\n",
        "export-manager||Export;Routing;Target|Exportiere den Bericht nach Confluence.\n",
    ),
    (
        "feedback|req|Feedback;Bug melden;report a bug;create issue;Issue anlegen;Issue erstellen;GitHub-Issue;Feature-Request|Melde diesen Bug als GitHub-Issue.\n",
        "feedback|req|Feedback;Issue;Bug melden|Melde diesen Bug als GitHub-Issue.\n",
    ),
    (
        "git|req|Git;Commit;Branch;Push;git pull;open PR;create PR;PR erstellen|Committe die Änderungen auf einem Feature-Branch.\n",
        "git|req|Git;Commit;Branch;Push;Pull|Committe die Änderungen auf einem Feature-Branch.\n",
    ),
    (
        "incident-responder||incident;outage;RCA;root cause;post-mortem;P0;P1|P0-Incident: Produktion down — koordiniere das RCA.\n",
        "incident-responder||incident;outage;RCA;root cause;post-mortem;hotfix;P0;P1|P0-Incident: Produktion down — koordiniere das RCA.\n",
    ),
    (
        "junior-developer||Trivialer Fix;kleiner Fix;≤2 Dateien;trivial fix|Kleiner Fix in maximal zwei Dateien.\n",
        "junior-developer||Trivialer Fix;kleiner Fix;≤2 Dateien|Kleiner Fix in maximal zwei Dateien.\n",
    ),
    (
        "knowledge-curator||Wiki-Schema;Knowledge-Schema;Wiki-Strategie;Wiki-Struktur;Knowledge-Engine;OKF|Evolviere das Wiki-Schema.\n",
        "knowledge-curator||Knowledge;Wiki;Wissen;Schema;Knowledge-Engine|Evolviere das Wiki-Schema.\n",
    ),
    (
        "knowledge-gardener||Wiki-Pflege;Links reparieren;Tags aufräumen;Wiki aufräumen|Räum die Wiki-Seiten auf.\n",
        "knowledge-gardener||Wiki-Pflege;Links reparieren;Tags aufräumen;Wiki aufräumen|Repariere die kaputten Wiki-Links.\n",
    ),
    (
        "knowledge-migrator||Migrieren;Wiki-Migration;Docs migrieren;Vorhandene Docs ins Wiki|Migriere die vorhandenen Docs ins Knowledge-Wiki.\n",
        "knowledge-migrator||Migrieren;Aufräumen;Wiki-Migration;Docs migrieren;Vorhandene Docs ins Wiki|Migriere die vorhandenen Docs ins Knowledge-Wiki.\n",
    ),
    (
        "meta-feedback||Meta-Feedback;Framework-Verbesserung;Framework-Feedback|Reiche den Verbesserungsvorschlag als Issue ein.\n",
        "meta-feedback||Meta-Feedback;Verbesserung|Reiche den Verbesserungsvorschlag als Issue ein.\n",
    ),
    (
        "product-manager||backlog;user story;sprint planning;prioritization;RICE;MoSCoW;roadmap;KPI;sprint planen|Plane den Sprint und priorisiere das Backlog.\n",
        "product-manager||backlog;user story;sprint planning;prioritization;RICE;MoSCoW;roadmap;KPI|Priorisiere das Backlog für den Sprint.\n",
    ),
    (
        "release||Release;version bump;neue Version;Changelog;release notes|Schreibe die Release Notes und erstelle den Release.\n",
        "release||Release;Version;Changelog|Erstelle den Release mit Changelog.\n",
    ),
    (
        "senior-developer||Komplex;Architekturentscheidung;Architektur-Entscheidung;schwieriger Bug;Cross-Cutting|Triff die Architektur-Entscheidung für das Auth-Modul.\n",
        "senior-developer||Komplex;Architektur;schwieriger Bug;Cross-Cutting|Triff die Architektur-Entscheidung für das Auth-Modul.\n",
    ),
    (
        "technical-writer||API reference;getting started;tutorial;SDK docs;quickstart;user guide;microcopy;externe Leser;external documentation|Schreibe die Anleitung für externe Nutzer.\n",
        "technical-writer||API reference;getting started;tutorial;SDK docs;release notes;quickstart;user guide;microcopy|Schreibe die Getting-Started-Doku.\n",
    ),
    (
        "test-executor||Tests ausführen;Test-Suite;Re-Run;Fix-Verify;CI-Verify;run tests;vorhandene Tests|Führe nur die vorhandenen Tests aus.\n",
        "test-executor||Tests ausführen;Test-Suite;Re-Run;Fix-Verify;CI-Verify|Führe die bestehende Test-Suite aus und melde die Counts.\n",
    ),
    (
        "pipeline:concept-development|Konzept erarbeiten;Konzept erstellen;Design-Doc;Architektur-Recherche\n",
        "pipeline:concept-development|Konzept;Design-Doc;Architektur-Recherche;Trade-offs\n",
    ),
    (
        "pipeline:docs-update|Doku-Update;Dokumentation aktualisieren;README aktualisieren;update docs\n",
        "pipeline:docs-update|Dokumentation;README;Docs;Doku\n",
    ),
    (
        "pipeline:quick-fix|schneller Fix;Hotfix;quick fix\n",
        "pipeline:quick-fix|Bug fixen;Bug beheben;Triage;schneller Fix;Hotfix\n",
    ),
    (
        "pipeline:refactor|Refactoring;Code aufräumen;Cleanup;Code verbessern\n",
        "pipeline:refactor|Refactoring;aufräumen;Cleanup;Code verbessern\n",
    ),
)


def _revert_plugin_routing_contribution(text: str) -> str:
    """Reverse the stage-3 plugin triggers for the AC-1 pin (IC-5/AC-18)."""
    for new, old in (
        (";Browser-Barrierefreiheit;Playwright|", ";Browser-Barrierefreiheit|"),
        ("Recherche;Graphify|", "Recherche|"),
    ):
        assert new in text, f"plugin contribution missing: {new[:60]!r}"
        text = text.replace(new, old, 1)
    return text


def _revert_intent_route_correction(text: str) -> str:
    """Reverse the intent route correction (2027-01-01) for the AC-1 pin."""
    for new, old in _INTENT_ROUTES_PAIRS:
        assert new in text, f"intent route correction missing: {new[:60]!r}"
        text = text.replace(new, old, 1)
    return text


_OLD_SECTION4 = """## 4. Developer tier selection
| Tier | When |
|------|------|
| `junior-developer` | Solution obvious, ≤2 files |
| `developer` | Standard, clear scope, ≤3 files |
| `senior-developer` | Architecture impact, risk |
| `principal-developer` | Last resort: `senior-developer` has failed 2+ times on the same task and returns `STATUS: escalate` with `RECOMMENDED_TIER: principal-developer` — requires explicit escalation gate (reason + metric per ESCALATE-Card intake, typically `repeated_failure` / `attempts: 2`, plus task summary + failure log), `orchestrator_only`, never called directly by other agents |

**Routing policy (Issue #346):** match order in §3.
Tier still in doubt after §3 → higher tier (below `principal-developer`). Max 1 escalation per task, except the explicit `senior-developer` → `principal-developer` last-resort gate.

**Task-size routing (issue #370):** Für Implementierungs-Tasks — Concept-Agent vorschalten, Developer-Tier nach Größe wählen. Signal-Keywords → Pipeline `concept-driven-dev` (§2). Concept-Agents vorschalten, NICHT selbst analysieren (Router, nicht Worker):

| Task size | Concept agents | Developer tier |
|:---------:|----------------|:--------------:|
| S (≤2 files) | *(skipped — solution obvious)* | `junior-developer` |
| M (3–8 files) | `concept-specifier` + `concept-reviewer` | `developer` |
| L (9–20 files) | `concept-specifier` + `concept-reviewer` | `senior-developer` |
| XL (>20 files) | `concept-architect` + `concept-reviewer` | `principal-developer` |

S: Pipeline überspringen, direkt delegieren. M–XL: erst `concept-driven-dev` (explore → specify → review), dann Implementierung gegen die freigegebene Spec. XL-Implementierung → `principal-developer` NUR mit freigegebener Concept-Basis (Approved Spec/Design); ohne Concept-Basis gilt unverändert der Last-Resort-Eskalations-Gate (reason + metric gemäß ESCALATE-Card intake, plus task summary + failure log, `senior-developer` failed 2+).

**Model range"""

_PAIRS_6B = (
    ('- **S** (≤2 Dateien, Lösung offensichtlich) → Workflow überspringen; Implementierung über die bestehende Pipeline, Rolle nach §4, kein Artefakt.', '- **S** (≤2 Dateien, Lösung offensichtlich) → Workflow überspringen; Implementierung über die bestehende Pipeline, Tier via `plan-driven.allowed_agents`, kein Artefakt.'),
    ('überschritten wird; das bestimmt den Prozess, nicht die Rolle. Die Dateizahl bleibt zusätzliches Signal.', 'überschritten wird. Die Dateizahl bleibt zusätzliches Signal.'),
    ('- Trivial or explicit "do it now" command → skip\n- **Complexity gate', '- Trivial or explicit "do it now" command → skip\n- effort-estimator (when active) ONLY as tie-breaker for ambiguous tier mapping (§3, step 4) — not default routing\n- **Complexity gate'),
    ('  3. Entwickler und Spezialisten nach Auswahl `implement`; andere aktive Rollen wie geplant; unbekannte oder `orchestrator` → Auswahl, sonst `developer`\n  4. Bei allen Fehlern: `developer` verwenden, Fehler in Status-Payload dokumentieren\n  Auswahl: `implement`\n', '  3. Prüfe: Agent in Stage `implement` ∈ {junior-developer, developer, senior-developer, frontend-component-engineer} → sonst `developer`\n  4. Bei allen Fehlern: `developer` verwenden, Fehler in Status-Payload dokumentieren\n'),
    ('2. background(agent="bug-feature-analyzer", prompt="Root-Cause belegen: root_cause + prior_attempts, betroffene Dateien nennen. Ein Symptom-Fix erfüllt das Gate nicht — ohne belegte Ursache wird fix nicht betreten.") → warten bis abgeschlossen\n3. background(agent="developer", prompt="Bugfix implementieren") → warten bis abgeschlossen\n  Auswahl: `implement`\n', '2. background(agent="bug-feature-analyzer", prompt="Root-Cause belegen: root_cause + prior_attempts. Ein Symptom-Fix erfüllt das Gate nicht — ohne belegte Ursache wird fix nicht betreten.") → warten bis abgeschlossen\n3. background(agent="developer", prompt="Bugfix implementieren") → warten bis abgeschlossen\n'),
    ('6. background(agent="developer", prompt="Implementierung gegen die freigegebene Spezifikation") → warten bis abgeschlossen\n  Auswahl: `implement`\n', '6. background(agent="developer", prompt="Implementierung gegen die freigegebene Spezifikation — Tier nach Task-Größe (S/M/L/XL): S junior-developer, M developer, L senior-developer, XL principal-developer") → warten bis abgeschlossen\n'),
    ('2. background(agent="developer", prompt="Refactoring implementieren ohne funktionale Änderungen") → warten bis abgeschlossen\n  Auswahl: `implement`\n', '2. background(agent="developer", prompt="Refactoring implementieren ohne funktionale Änderungen") → warten bis abgeschlossen\n'),
    ('4. **Gleichstand** oder unscharfes Ziel: genau eine Rückfrage nach §11; nie best-effort dispatchen.', '4. **Gleichstand** oder unscharfes Ziel: zwischen Entwickler-Stufen `effort-estimator` (nie Default-Routing), sonst genau eine Rückfrage nach §11; nie best-effort dispatchen.'),
    ('Direkte Reviews und Umsetzungen sowie Stages mit `Auswahl:` → Rollen nach `.claude/pipeline-details/_selections.md`.', 'Direkte Reviews und Stages mit `Auswahl:` → Rollen nach `.claude/pipeline-details/_selections.md`.'),
    ('3. Expected result concrete enough?\n4. Umsetzung: `rating:`-Zeile vollständig und Rolle passend zur Matrix?\n', '3. Expected result concrete enough?\n'),
)

def _revert_developer_tiers_6b(text: str) -> str:
    """Reverse the stage 6b matrix block and pipeline changes for the AC-1 pin."""
    for new, old in _PAIRS_6B:
        assert new in text, f"stage 6b text missing: {new[:60]!r}"
        text = text.replace(new, old, 1)
    start = text.find("## 4. Developer tier selection\n")
    end = text.find("**Per-task tier override", start)
    assert start != -1 and end != -1
    old_section = _OLD_SECTION4.rsplit("\n\n**Model range", 1)[0] + "\n\n"
    return text[:start] + old_section + text[end:]


def _revert_routing_text_1b(text: str) -> str:
    """Reverse the stage 1b routing text for the AC-1 pin (each pair must be present)."""
    for new, old in _ROUTING_1B_PAIRS:
        assert new in text, f"stage 1b routing text missing: {new[:60]!r}"
        text = text.replace(new, old, 1)
    return text


def _revert_spec_plan_gate_wave(text: str) -> str:
    """Reverse the #1794 spec/plan gate prompt wave for the AC-1 pin."""
    text = text.replace(
        "> **Spec/Plan-Workflow aktiv** — Phasen `classify → spec-draft (concept-specifier; "
        "XL concept-architect) → concept-reviewer report → user approval → plan (planner, "
        "nur gegen Status: APPROVED) → execute` (Details unten).",
        _SPEC_PLAN_OLD_BANNER,
        1,
    )
    text = re.sub(
        r"Nur bei aktivem Workflow \(`spec-plan-enabled`\):.*?"
        r"(?=\n\n\*\*classify \(F7\):)",
        lambda _match: _SPEC_PLAN_OLD_INTRO,
        text,
        count=1,
        flags=re.S,
    )
    text = _SPEC_PLAN_464_RE.sub("", text, count=1)
    text = text.replace(
        "- **M** (3–8 Dateien) → Bounded: Stages specify → review → approve → plan (Spec + Review-Report + Plan).",
        "- **M** (3–8 Dateien) → Bounded: Stages specify → approve → plan (Spec + Plan).",
        1,
    )
    text = text.replace(
        "- **L** (9–20 Dateien) → Bounded mit Review-Loop: Stages specify → review (Loop) → approve → plan (Spec + Review-Report + Plan).",
        "- **L** (9–20 Dateien) → Bounded mit Review-Loop: Stages specify → review (Loop) → approve → plan.",
        1,
    )
    text = text.replace(
        "- **XL** (>20 Dateien ODER qualitatives Zusatzkriterium F7) → Architectural: Systemdesign + specify, dann review → approve → plan (Design + Spec + Review-Report + Plan).",
        "- **XL** (>20 Dateien ODER qualitatives Zusatzkriterium F7) → Architectural: Stage specify mit vorgelagertem Systemdesign, dann approve → plan (Design + Spec + Plan).",
        1,
    )
    text = _SPEC_PLAN_BODY_RE.sub(lambda _match: _SPEC_PLAN_OLD_BODY, text, count=1)
    text = text.replace(
        "| M (3–8 files) | `concept-specifier` + `concept-reviewer` | `developer` |",
        "| M (3–8 files) | `concept-specifier` (+ review loop) | `developer` |",
        1,
    )
    text = text.replace(
        "- **Write** — ONLY own checkpoint/status control files (e.g. `.meta-viz/checkpoints/...`, tracker/status); NEVER repo files (specs, plans, reviews, code)",
        "- **Write** — checkpoints/artifacts",
        1,
    )
    text = _SPEC_PLAN_COMPLETION_RE.sub("```", text, count=1)
    return text


def _routing_detail_lines(config: dict, project_root: Path) -> list[str]:
    """Render the routing detail file for *config* and return its lines."""
    project_root.mkdir(parents=True, exist_ok=True)
    variables, _warnings = build_variables(config, _REPO_ROOT, project_root)
    detail_doc = render_routing_detail(
        variables.get("_ROUTING_MODEL_RULES") or [], root=_REPO_ROOT
    )
    return detail_doc.splitlines()


def _adr_recommendation_table(text: str) -> dict[str, dict[str, str]]:
    rows: dict[str, dict[str, str]] = {}
    pattern = re.compile(
        r"^\s*\|\s*`(S|M|L|XL)`\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|",
        re.MULTILINE,
    )
    for match in pattern.finditer(text):
        rows[match.group(1)] = {"min": match.group(2), "max": match.group(3)}
    return rows


def test_section4_paragraph_renders_the_four_statements(tmp_path):
    rendered, _variables = _render_full(tmp_path / "full")
    paragraph = _paragraph_line(rendered)

    # (a) bracket source: model_range in the project config
    assert "`model_range`" in paragraph
    assert "Projekt-Config" in paragraph
    # (b) sync clamps declared size_class roles at render time
    assert "klemmt Rollen mit deklariertem `size_class`" in paragraph
    assert "beim Rendern" in paragraph
    # (c) tier_override wins (AC-4), stays inside the bracket, is audited
    assert "`payload.tier_override` gewinnt gegenüber der Klammer (AC-4)" in paragraph
    assert "innerhalb der Klammer" in paragraph
    assert "`tier_override=<tier> (applied|rejected: <reason>)`" in paragraph
    # (d) no second truth: pointer to MODEL_RANGE_DEFAULT / ADR 0010
    assert "`MODEL_RANGE_DEFAULT`" in paragraph
    assert "ADR 0010" in paragraph
    assert "nicht dupliziert" in paragraph


def test_paragraph_sits_between_task_size_table_and_tier_override(tmp_path):
    rendered, _variables = _render_full(tmp_path / "full")
    paragraph = _paragraph_line(rendered)

    assert rendered.index(_TABLE_LAST_ROW) < rendered.index(paragraph)
    assert rendered.index(paragraph) < rendered.index(_TIER_OVERRIDE_START)


def test_paragraph_size_set_matches_model_range_sizes(tmp_path):
    rendered, _variables = _render_full(tmp_path / "full")
    paragraph = _paragraph_line(rendered)

    sizes = tuple(re.findall(r"`(S|M|L|XL)`", paragraph))
    assert sizes == MODEL_RANGE_SIZES


def test_adr_recommendation_table_matches_model_range_default():
    assert _ADR_0010.is_file(), f"ADR 0010 missing: {_ADR_0010}"
    table = _adr_recommendation_table(_ADR_0010.read_text(encoding="utf-8"))

    assert table == MODEL_RANGE_DEFAULT
    assert tuple(table) == MODEL_RANGE_SIZES


def test_paragraph_does_not_duplicate_the_recommendation_table(tmp_path):
    rendered, _variables = _render_full(tmp_path / "full")
    paragraph = _paragraph_line(rendered)

    assert "|---" not in paragraph
    assert not re.search(
        r"\|\s*(?:nano|fast|balanced|powerful|max)\b", paragraph
    )
    for bounds in MODEL_RANGE_DEFAULT.values():
        for tier in bounds.values():
            assert f"`{tier}`" not in paragraph, tier


def test_without_model_range_only_the_two_named_ac1_deltas(tmp_path):
    """AC-1 (Rev. 3): absent ``model_range`` => no ``model_range``-caused change.

    User decision Option A (2026-12-14): the template change is allowed to move
    the render in exactly two named places, both asserted here instead of being
    masked away:

    1. the documenting §4 paragraph ``Model range (Taskgröße → Tier-Klammer)``,
       rendered unconditionally — present exactly once;
    2. the template version line (``8.18.0`` -> ``8.19.0`` at the #960 wave;
       the current golden is re-pinned to ``8.24.0`` by the later
       delegation-first, #1004 §7a, D9/D10/D11 local-routing, #1773
       no-micro-spawn and #1674 refused-commit-fallback waves, which are
       reversed below).

    Every other line stays byte-identical to the frozen ``1998619e`` golden,
    and no line outside the paragraph — nor the routing detail file — mentions
    ``model_range``.
    """
    import difflib
    import hashlib

    import tests.test_orchestrator_compact_sections as compact

    rendered, variables = _render_full(tmp_path / "full")
    current = compact._normalize(rendered, variables)
    golden = compact._normalize(
        _GOLDEN_1998619E.read_text(encoding="utf-8"), variables
    )

    # No model_range-caused change: the render is exactly the rebaselined golden.
    assert current == golden, "\n".join(
        difflib.unified_diff(
            golden.splitlines(), current.splitlines(), "golden", "render", lineterm="", n=2
        )
    )

    # Exception 1: the documenting paragraph is present exactly once.
    _paragraph_line(golden)

    # Exception 2: the template version line and the pin derived from it.
    assert _pin_value(golden, "version") == "8.28.0"
    assert _pin_value(golden, "generated-from").endswith("/orchestrator.md@8.28.0")

    # Everything else: byte-identical to the frozen pre-#960 golden once the
    # #960 deltas and the later waves are reversed (paragraph dropped,
    # delegation-first §1a/Research Brief reverted, §7a resume subsection
    # reverted, pins ported back to 8.18.0).
    without_deltas = _with_version_pin(_without_paragraph(golden), "8.18.0")
    without_deltas = _revert_plugin_routing_contribution(without_deltas)
    without_deltas = _revert_intent_route_correction(without_deltas)
    without_deltas = _revert_developer_tiers_6b(without_deltas)
    without_deltas = _revert_routing_text_1b(without_deltas)
    without_deltas = _revert_local_routing_wave(without_deltas)
    without_deltas = _revert_delegation_first_wave(without_deltas)
    without_deltas = _revert_resume_wave(without_deltas)
    without_deltas = _revert_refusal_fallback_wave(without_deltas)
    without_deltas = _revert_ask_user_wave(without_deltas)
    without_deltas = _revert_spec_plan_gate_wave(without_deltas)
    digest = hashlib.sha256(without_deltas.encode("utf-8")).hexdigest()
    assert digest == _FROZEN_GOLDEN_SHA256, (
        "the render moved outside the two named AC-1 deltas: "
        f"expected frozen {_FROZEN_GOLDEN_SHA256}, got {digest}"
    )

    # No model_range mention survives outside the paragraph.
    assert "model_range" not in without_deltas
    assert all(
        "model_range" not in line
        for line in _routing_detail_lines(
            load_config(_REPO_ROOT / "tests" / "fixtures" / "golden-config" / "project.yaml"),
            tmp_path / "routing",
        )
    )


def test_model_range_present_leaves_paragraph_unchanged_and_detail_clean(tmp_path):
    """IC-5: model_range enters neither the template nor the routing detail."""
    base_config = load_config(_REPO_ROOT / "tests" / "fixtures" / "golden-config" / "project.yaml")
    with_range = dict(base_config)
    with_range["model_range"] = {
        size: dict(bounds) for size, bounds in MODEL_RANGE_DEFAULT.items()
    }

    without_render = _render_with_config(base_config, tmp_path / "without")
    with_render = _render_with_config(with_range, tmp_path / "with")

    assert _paragraph_line(with_render) == _paragraph_line(without_render)
    assert with_render == without_render

    detail_lines = _routing_detail_lines(with_range, tmp_path / "routing")
    assert detail_lines
    assert all("model_range" not in line for line in detail_lines)


def test_orchestrator_version_bumped_to_8_24_0():
    frontmatter = _TEMPLATE.read_text(encoding="utf-8").split("\n---", 1)[0]
    match = re.search(r'^version:\s*"?([^"\n]+)"?', frontmatter, re.MULTILINE)
    assert match, "orchestrator template has no frontmatter version"
    assert match.group(1) == "8.28.0"
