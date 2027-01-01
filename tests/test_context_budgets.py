"""Per-provider context budgets as ceilings (QG-4, AC-07/AC-26 of SPEC-CONTEXT-PROFILES-2026-10-11).

``FULL_BUDGET_CEILINGS`` pins the measured Ist-values of the ``full`` profile
(Spec section 2, re-measured with ``measure_artifacts`` on the provider-matrix
projects of tests/test_ac01_render_identity.py) as upper bounds. Any change
that grows an artifact beyond its ceiling turns this test red.

``COMPACT_BUDGET_CEILINGS`` does the same for the opt-in ``compact`` profile
(measured through ``context_report.render_into_work_dir(..., profile="compact")``),
and ``COMPACT_BUDGET_TARGETS`` records the AC-26 size *targets* as ESTIMATE data
(Spec section 11) -- they are goals, not measurements, and are never asserted as
met while ``compact`` ships opt-in/unverified (IC-36).

Tolerance rationale: the measured projects contain the scratch root path and a
date stamp, so sizes vary by a few bytes between runs. The ceiling is
Ist + max(``TOLERANCE_MIN_BYTES``, ``TOLERANCE_RATIO`` * Ist), i.e. small
enough to catch real growth, large enough to be path-length independent.

The tolerance max(256 B, 2 %) is our interpretation of QG-4/AC-07, which does
not fix a number: it absorbs date and scratch-path jitter. For large artifacts
2 % is wide (e.g. ~11 KB on a 577 KB roster), so the ceiling is a guard against
growth, not an exact pin. To bound that, the tolerance is additionally capped at
``TOLERANCE_MAX_BYTES`` (4 KB). The tolerance could be made precise by a spec
revision of QG-4/AC-07.

Run: python3 -m pytest tests/test_context_budgets.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import context_report as cr  # noqa: E402
from lib.consistency import context_budget as cb  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402
from lib.providers import load_provider_capabilities, load_providers_config  # noqa: E402
from lib.tmp_paths import resolve_tmp_paths  # noqa: E402
from tests.conftest import ALL_PROVIDERS  # noqa: E402
from tests.test_ac01_render_identity import _make_project  # noqa: E402

TOLERANCE_MIN_BYTES = 256
TOLERANCE_RATIO = 0.02
TOLERANCE_MAX_BYTES = 4096

#: Compatibility export: the re-pin helper (``scripts/measure_context_repin.py``)
#: imports ``_PROVIDERS`` from this module. It is an alias of the central
#: registry constant (issue #1240), so helper and tests cannot drift apart.
_PROVIDERS = ALL_PROVIDERS

# Ist-values in bytes (data table). Matches Spec section 2 (Claude orchestrator
# 90,691 B, CLAUDE.md ~2.5 KB, Claude rules 17.9-18.3 KB, AGENTS.md 25.6 KB / Gemini 33 KB).
# Re-pinned in Task 0e.2 (meta-doctor role + agent-meta-manager 1.24.0 consumer section:
# harness-roster +~9.7 KB, orchestrator +0.5-0.6 KB, AGENTS.md +~90 B).
# Re-pinned again after the review fixes (meta-doctor allowlist text, manager input_contracts without task-spec-v1).
# Known, unexplained deviation: Continue rules measure 19,004 B vs. 18,591 B in the
# spec; the Ist-value below pins the measurement, the delta is not yet clarified.
# Re-pinned for the default pipeline drop (IC-18 no. 2, Task 1.10): orchestrator -3.8..-4.5 KB per provider.
# Re-pinned for the tier-chain gate (IC-18 no. 5, Task 1.13): default orchestrator -762 B per provider.
# Re-pinned for the data-driven anti-recursion block (IC-18 no. 6, Task 1.14): default drops /validator (-10 B).
# Re-pinned for the orchestrator prose gating (IC-18 no. 8, Task 1.16): SE prose off by default, dropped pipelines no longer named.
# Re-pinned for the IC-30 triage (IC-18 no. 11, Task 1.19): documenter KE route and bug-feature-analyzer SE rows drop in the default (harness-roster -263 B).
# Re-pinned for PR E (IC-15 no. 1/9/12, Tasks 1.21/1.23/1.33): AGENTS.md lists only active sharers and
# no hard-wired banner, use-lazy-rules is not rendered without existing skills (-1.0 KB rules/entry file),
# Codex/Mammouth no longer write their unread rules dirs (their `rules` pin is dropped). Only decreases.
# Re-pinned in Task 30 (2e.4, IC-27/AC-90): the `agent-meta-manager` template gains the section
# `## 10c. Optimizer-Vorschläge anwenden (Advisory Mode)` (the Analyse/Vorschau/Anwendung chain) —
# ~2.3 KB on every provider roster (the 6 providers with a harness-roster; 2,346 B in the Claude
# render, measured — the placeholder substitutions make the exact value provider-dependent) and on
# their always-loaded set; every other artifact is unchanged by this task. The re-pin additionally
# absorbs the stale pins left by the Phase-2 tasks 2e.2/2e.3 (registration of the new role
# `meta-optimizer`: roster rows in the orchestrator, the AGENTS.md agent table and the per-provider
# agent files, ~+7.5 KB roster) and by the compact-profile work: at HEAD the gate was already RED
# before this task started (e.g. Claude/harness-roster 588,854 B vs. ceiling 585,370 B; compact
# 534,875 B vs. 532,390 B). The pins below are therefore re-measured from the current state, not
# extrapolated.
# The polish round of Task 30 (2e.4) completes the §10c "No manual edit" rule by the §13 reference
# ("§3/§5/§8" -> "§3/§5/§8/§13 (confirmation, schema check, re-sync, SE cascade)"): +17 B on every
# provider roster and on the always-loaded set, no other artifact changes.
#
# ABSORBED DELTAS OF THIS RE-PIN (measured, not extrapolated — HEAD pin -> measured Ist).
# The list is COMPLETE for both profiles: every artifact with a non-zero delta is named below.
# A later re-pin must nevertheless re-measure EVERY artifact — this list documents THIS re-pin, it
# is not a maintenance promise. That is what keeps a stale pin from being inherited silently.
# `full` profile:
#   * harness-roster (the `meta-optimizer` registration + the new §10c section):
#     Claude 581,274 -> 591,201 (+9,927), Codex 575,241 -> 585,156 (+9,915),
#     KimiCode 566,366 -> 577,663 (+11,297), Mammouth 568,677 -> 573,719 (+5,042),
#     Opencode 577,758 -> 587,666 (+9,908), ZCode 565,162 -> 575,003 (+9,841).
#   * always-loaded (roster + entry-file + rules deltas):
#     Claude +9,927, Codex +9,932, Continue -50, Copilot +14, KimiCode +11,314, Mammouth +5,059,
#     Opencode +9,925, ZCode +9,858.
#   * orchestrator (the `meta-optimizer` routing rows):
#     Claude 85,147 -> 85,530 (+383), Codex 84,587 -> 85,145 (+558),
#     Continue 69,871 -> 70,180 (+309), Copilot 69,747 -> 70,056 (+309),
#     Gemini 85,169 -> 85,552 (+383), KimiCode 70,468 -> 71,943 (+1,475),
#     Mammouth 70,242 -> 70,481 (+239), Opencode 84,835 -> 85,218 (+383),
#     ZCode 70,443 -> 70,752 (+309).
#   * entry-file: Codex/KimiCode/Mammouth/Opencode/ZCode +17 B each (the `meta-optimizer` row in the
#     agent table), Continue 374 -> 358 (-16), Copilot 9,425 -> 9,457 (+32),
#     Gemini 31,715 -> 31,841 (+126); Claude unchanged.
#   * rules: Continue 20,174 -> 20,140 (-34), Copilot 19,954 -> 19,936 (-18); Claude/Gemini unchanged.
#   * `Gemini/always-loaded` 48,983 -> 31,841 B (-17,142 B) — the largest absorbed delta, a
#     **pre-existing stale pin** from the Phase-1 / compact-profile work (the Gemini rules are
#     embedded into the shared AGENTS.md, so no separate rules artifact counts into the
#     always-loaded set). NOT caused by Task 30; the next re-pin must not inherit it silently.
# RE-PIN (literature evidence gates, review round 2): eight new review roles registered (roster +85 KB, orchestrator +5.9 KB, agent-table rows +864 B)
# Absorbed deltas of this re-pin (measured, not extrapolated):
#   * Claude/always-loaded: 610980 -> 696038 (+85058)
#   * Claude/harness-roster: 591201 -> 676259 (+85058)
#   * Claude/orchestrator: 85530 -> 91418 (+5888)
#   * Codex/always-loaded: 609316 -> 694297 (+84981)
#   * Codex/entry-file: 24160 -> 25024 (+864)
#   * Codex/harness-roster: 585156 -> 669273 (+84117)
#   * Codex/orchestrator: 85145 -> 91033 (+5888)
#   * Continue/orchestrator: 70180 -> 75570 (+5390)
#   * Copilot/always-loaded: 29393 -> 30823 (+1430)
#   * Copilot/entry-file: 9457 -> 10887 (+1430)
#   * Copilot/orchestrator: 70056 -> 75446 (+5390)
#   * Gemini/always-loaded: 31841 -> 33667 (+1826)
#   * Gemini/entry-file: 31841 -> 33667 (+1826)
#   * Gemini/orchestrator: 85552 -> 91440 (+5888)
#   * KimiCode/always-loaded: 601837 -> 687531 (+85694)
#   * KimiCode/entry-file: 24174 -> 25038 (+864)
#   * KimiCode/harness-roster: 577663 -> 662493 (+84830)
#   * KimiCode/orchestrator: 71943 -> 77499 (+5556)
#   * Mammouth/always-loaded: 597890 -> 682788 (+84898)
#   * Mammouth/entry-file: 24171 -> 25035 (+864)
#   * Mammouth/harness-roster: 573719 -> 657753 (+84034)
#   * Mammouth/orchestrator: 70481 -> 75871 (+5390)
#   * Opencode/always-loaded: 611901 -> 697208 (+85307)
#   * Opencode/entry-file: 24235 -> 25099 (+864)
#   * Opencode/harness-roster: 587666 -> 672109 (+84443)
#   * Opencode/orchestrator: 85218 -> 91105 (+5887)
#   * ZCode/always-loaded: 600076 -> 685404 (+85328)
#   * ZCode/entry-file: 25073 -> 25937 (+864)
#   * ZCode/harness-roster: 575003 -> 659467 (+84464)
#   * ZCode/orchestrator: 70752 -> 76142 (+5390)
# RE-PIN (literature round 2 follow-up, fixes A-F, 2026-10-26): every artifact re-measured
# on the provider matrix, not extrapolated. Cause split, verified by re-rendering the
# pre-fix merge state (c7be7616) and the working tree file by file:
#   * A (name-only roles excluded from the rendered agent table): -1,177 B on the
#     orchestrator of every provider and -1,177 B on each AGENTS.md entry file (Codex,
#     Gemini, KimiCode, Mammouth, Opencode, ZCode). The table drops the 12 name-only rows
#     active in the matrix (the eight literature roles plus intern-developer, meta-doctor,
#     meta-optimizer, template-auditor). Claude's CLAUDE.md carries no agent table.
#   * C/D (arrow decoupling in the literature templates): chaos-engineer -79 B,
#     reproducible-builds-engineer -76 B, ux-researcher +29 B per provider artifact.
#     E's gated dispatch rows are render-neutral in the matrix (every role active, so the
#     rows stay), F only touches the standalone export: 0 B here.
#   * Pre-existing post-merge drift (f9e3f3e5, tmp-sink): test-executor.md shrank 17 B
#     (7,215 -> 7,198), so the roster/always-loaded pins were 17 B high before this
#     re-pin. Absorbed here; not caused by A-F.
# Absorbed deltas (old pin -> measured Ist), `full` profile:
#   * orchestrator, all nine: -1,177 B each (Claude 91418 -> 90241, Codex 91033 -> 89856,
#     Continue 75570 -> 74393, Copilot 75446 -> 74269, Gemini 91440 -> 90263,
#     KimiCode 77499 -> 76322, Mammouth 75871 -> 74694, Opencode 91105 -> 89928,
#     ZCode 76142 -> 74965).
#   * entry-file, six AGENTS.md providers: -1,177 B each (Codex 25024 -> 23847,
#     Gemini 33667 -> 32490, KimiCode 25038 -> 23861, Mammouth 25035 -> 23858,
#     Opencode 25099 -> 23922, ZCode 25937 -> 24760); Claude/Continue/Copilot unchanged.
#   * harness-roster, six roster providers: -1,303 B each (Claude 676259 -> 674939,
#     Codex 669273 -> 667953, KimiCode 662493 -> 661173, Mammouth 657753 -> 656433,
#     Opencode 672109 -> 670789, ZCode 659467 -> 658147) = -1,177 orchestrator -126 roles.
#   * always-loaded: Claude 696038 -> 694718 (-1,303, roster only); Codex
#     694297 -> 691800, KimiCode 687531 -> 685034, Mammouth 682788 -> 680291,
#     Opencode 697208 -> 694711, ZCode 685404 -> 682907 (-2,480 each: entry + roster);
#     Gemini 33667 -> 32490 (-1,177, entry only); Continue/Copilot unchanged.
# RE-PIN (literature evidence gates, review round 2): one evidence-gate rule per role in eight role templates (+7,228 B roster, +1,258 B orchestrator)
# Absorbed deltas of this re-pin (measured, not extrapolated):
#   * Claude/always-loaded: 610980 -> 618208 (+7228)
#   * Claude/harness-roster: 591201 -> 598429 (+7228)
#   * Claude/orchestrator: 85530 -> 86788 (+1258)
#   * Codex/always-loaded: 609316 -> 616544 (+7228)
#   * Codex/harness-roster: 585156 -> 592384 (+7228)
#   * Codex/orchestrator: 85145 -> 86403 (+1258)
#   * Continue/orchestrator: 70180 -> 71438 (+1258)
#   * Copilot/orchestrator: 70056 -> 71314 (+1258)
#   * Gemini/orchestrator: 85552 -> 86810 (+1258)
#   * KimiCode/always-loaded: 601837 -> 609065 (+7228)
#   * KimiCode/harness-roster: 577663 -> 584891 (+7228)
#   * KimiCode/orchestrator: 71943 -> 73201 (+1258)
#   * Mammouth/always-loaded: 597890 -> 605118 (+7228)
#   * Mammouth/harness-roster: 573719 -> 580947 (+7228)
#   * Mammouth/orchestrator: 70481 -> 71739 (+1258)
#   * Opencode/always-loaded: 611901 -> 619145 (+7244)
#   * Opencode/harness-roster: 587666 -> 594910 (+7244)
#   * Opencode/orchestrator: 85218 -> 86476 (+1258)
#   * ZCode/always-loaded: 600076 -> 607304 (+7228)
#   * ZCode/harness-roster: 575003 -> 582231 (+7228)
#   * ZCode/orchestrator: 70752 -> 72010 (+1258)
# RE-PIN (merge of origin/main, tmp-sink injection; 2026-10-25): the merge changed the
# rendered text of the git/tester/security-auditor/database-reviewer/incident-responder/
# performance-optimizer/se-senior-developer role files, so every aggregate that contains
# those files shrank by 16-17 B (the replacement of the system-temp paths is shorter than
# the old literals). Measured, not extrapolated. Complete list of non-zero deltas:
#   * harness-roster: Claude 598429 -> 598413 (-16), Codex 592384 -> 592368 (-16),
#     KimiCode 584891 -> 584875 (-16), Mammouth 580947 -> 580931 (-16),
#     Opencode 594910 -> 594893 (-17), ZCode 582231 -> 582215 (-16).
#   * always-loaded: Claude 618208 -> 618192 (-16), Codex 616544 -> 616528 (-16),
#     KimiCode 609065 -> 609049 (-16), Mammouth 605118 -> 605102 (-16),
#     Opencode 619145 -> 619128 (-17), ZCode 607304 -> 607288 (-16).
#   * orchestrator: Opencode 86476 -> 86475 (-1). Every other artifact is unchanged
#     (entry-file, rules, Continue/Copilot/Gemini and all their artifacts).
# MERGE RE-PIN (main bb92039f / #1013 into feat/lit-r2-new-roles / #1015, 2026-10-26):
# measured on the merged tree with `measure_artifacts`, not merged arithmetically. The two
# parents had rebaselined independently; against the main (#1013 + tmp-sink) pin the merged
# tree absorbs #1015's eight review roles and follow-up series A-F:
#   * roster/always-loaded: Claude +82,497 (598,413 -> 680,910), Codex +81,556
#     (592,368 -> 673,924), KimiCode +82,269 (584,875 -> 667,144), Mammouth +81,473
#     (580,931 -> 662,404), Opencode +81,867 (594,893 -> 676,760), ZCode +81,903
#     (582,215 -> 664,118).
#   * orchestrator: +3,453 Claude/Codex/Gemini/Opencode, +3,121 KimiCode, +2,955
#     Continue/Copilot/Mammouth/ZCode — the #1015 routing rows net of the 12 name-only
#     table rows removed by fix A.
#   * entry-file: -313 on the six AGENTS.md providers (+864 from #1015's rows, -1,177
#     from fix A), Copilot +1,430; Continue/Gemini and every `rules` artifact unchanged.
# Against the branch (#1015 + A-F) pin the same tree adds exactly #1013's evidence gates:
# +5,971 B roster/always-loaded on the six roster providers (seven of the eight enriched
# roles are active in the matrix; `se-senior-developer` is gated off), orchestrator,
# entry-file and rules unchanged.
# RE-PIN (wave 3 PR A, `rules/1-generic/branch-guard.md` item 5, 2026-10-29): measured on
# this tree with `measure_artifacts`, not derived arithmetically. Item 5 documents the
# `}` gap of the fork-bomb scan pattern and the fail-closed 512-character body limit; it
# grows the rendered rules text by 382 B and with it every artifact that embeds that text.
# Complete list of non-zero deltas (old pin -> measured Ist):
#   * rules (rules dir of the three `has_rules` providers): Claude 17,268 -> 17,650 (+382),
#     Continue 20,140 -> 20,522 (+382), Copilot 19,936 -> 20,318 (+382).
#   * entry-file, six AGENTS.md providers (they embed the rules text; Claude's CLAUDE.md
#     and Continue/Copilot instruction files do not): Codex 23,847 -> 24,229,
#     Gemini 32,490 -> 32,872, KimiCode 23,861 -> 24,243, Mammouth 23,858 -> 24,240,
#     Opencode 23,922 -> 24,304, ZCode 24,760 -> 25,142 — +382 each. Claude 2,511 and
#     Continue 358 unchanged.
#   * always-loaded: +382 where only `rules` (Continue 20,498 -> 20,880, Copilot
#     30,823 -> 31,205) or only the entry file (Gemini 32,490 -> 32,872) carries the rule;
#     +376 on the six roster providers, i.e. +382 rules -6 roster (Claude 700,689 ->
#     701,065, Codex 697,771 -> 698,147, KimiCode 691,005 -> 691,381, Mammouth
#     686,262 -> 686,638, Opencode 700,682 -> 701,058, ZCode 688,878 -> 689,254).
#   * harness-roster, six roster providers: -6 B each (Claude 680,910 -> 680,904, Codex
#     673,924 -> 673,918, KimiCode 667,144 -> 667,138, Mammouth 662,404 -> 662,398,
#     Opencode 676,760 -> 676,754, ZCode 664,118 -> 664,112). NOT an item-5 effect — the
#     rule is not part of the roster: a pre-existing pin surplus, confirmed by re-rendering
#     the pin commit (c858d18d, whose Claude roster already measures 680,904 B). Absorbed
#     here so it is not inherited silently; the file responsible is not identified.
#   * orchestrator, all nine: unchanged (Claude 90,241, Codex 89,856, Continue 74,393,
#     Copilot 74,269, Gemini 90,263, KimiCode 76,322, Mammouth 74,694, Opencode 89,928,
#     ZCode 74,965).
# RE-PIN (2026-11-02, manager §18 "Test environments" recipe): measured on this tree
# with `measure_artifacts`, not derived arithmetically. The manager's new unconditional
# recipe text (~2.5 KB) lands in every agent file, i.e. in every provider's
# `harness-roster` and `always-loaded`: +4,599..+4,601 B per roster provider. The same
# tree also carries a pre-existing +1 B of `rules/1-generic/branch-guard.md` (net +1 B
# at 0068d18f vs the 2cd8b160 pin) that enters the `rules` artifacts and everything
# embedding them. Complete list of non-zero deltas (old pin -> measured Ist):
#   * harness-roster, six roster providers: Claude 680,904 -> 685,503 (+4,599),
#     Codex 673,918 -> 678,518 (+4,600), KimiCode 667,138 -> 671,737 (+4,599),
#     Mammouth 662,398 -> 666,997 (+4,599), Opencode 676,754 -> 681,353 (+4,599),
#     ZCode 664,112 -> 668,711 (+4,599).
#   * always-loaded: the six roster providers above +4,600/+4,601 (Claude 701,065 ->
#     705,665, Codex 698,147 -> 702,748, KimiCode 691,381 -> 695,981, Mammouth
#     686,638 -> 691,238, Opencode 701,058 -> 705,658, ZCode 689,254 -> 693,854);
#     Continue 20,880 -> 20,881, Copilot 31,205 -> 31,206, Gemini 32,872 -> 32,873
#     (+1 each, rules/entry artifact only).
#   * entry-file, six AGENTS.md providers: +1 each (Codex 24,229 -> 24,230, KimiCode
#     24,243 -> 24,244, Mammouth 24,240 -> 24,241, Opencode 24,304 -> 24,305, ZCode
#     25,142 -> 25,143; Gemini is counted in always-loaded above, same +1). Claude
#     2,511, Continue 358 and Copilot 10,887 are unchanged.
#   * rules: Claude 17,650 -> 17,651, Continue 20,522 -> 20,523, Copilot 20,318 ->
#     20,319 (+1 each).
#   * orchestrator, all nine: unchanged.
# MERGE RE-PIN (main #1151 G1 into #1157 `fix/orchestrator-tools-handback`, 2026-11-07):
# measured with `measure_artifacts` on the merged tree, not derived arithmetically. Each side
# alone stayed inside the tolerance (#1157: `a2a-delegation-gates` +307 B; G1: the rendered
# `use-orchestrator` strict/worker-git sentences +250 B), their union (+557 B on every
# artifact embedding the rules) does not. Exactly the nine failing entries are re-pinned:
#   * rules: Claude 17,651 -> 18,208, Continue 20,523 -> 21,080, Copilot 20,319 -> 20,876.
#   * entry-file (AGENTS.md embeds the rules): Codex 24,230 -> 24,787, KimiCode 24,244 ->
#     24,801, Mammouth 24,241 -> 24,798, Opencode 24,305 -> 24,862, ZCode 25,143 -> 25,700.
#   * always-loaded: Continue 20,881 -> 21,438.
# Measured deltas left inside the tolerance on purpose (pins unchanged): orchestrator +756 B
# (+781 Claude; the #1157 template text), harness-roster +793..+838 B, always-loaded
# +1,350..+1,395 B on the roster providers, Copilot +575 B, Gemini entry-file/always-loaded
# 32,873 -> 33,430 (+557, ceiling 33,530), Copilot entry-file +18 B.
# MERGE RE-PIN (main #1157/#1162 into #1158 G4 `fix/dod-gating-spec-gate`, 2026-11-07): measured
# with `measure_artifacts` on the merged tree. Main's Copilot always-loaded +575 B (left in the
# tolerance) plus G4's longer `max_depth` soft-gate row (+71 B on every `rules`/AGENTS.md
# artifact) exceeds the ceiling. Exactly the one failing entry is re-pinned:
#   * always-loaded: Copilot 31,206 -> 31,852.
# Left inside the tolerance (pins unchanged): rules/entry-file +71 B, orchestrator +756 B
# (+781 Claude), harness-roster +519..+564 B, roster always-loaded +1,147..+1,192 B.
# NEAR LIMIT: Gemini entry-file/always-loaded 33,501 B vs ceiling 33,530 B (29 B headroom).
# RE-PIN (issue #1161 G7, compact route_intent JSON, 2026-11-07): the json routing block is
# serialized with separators=(",", ":") instead of indent=2 (same data, -18,839 B per
# orchestrator). Only shrinks, so nothing failed; the orchestrator entries of the four json
# providers are re-pinned to the measured value for traceability:
#   * orchestrator: Claude 90,241 -> 72,183, Codex 89,856 -> 71,773, Gemini 90,263 -> 72,180,
#     Opencode 89,928 -> 71,845.
# Left unchanged (shrink only, pins sit above the measurement): harness-roster/always-loaded
# of Claude/Codex/Opencode (-18.3..-18.4 KB; the roster carries the orchestrator file).
# YAML-format providers and the compact profile (line block, no JSON) are unaffected.
# RE-PIN (2026-11-18, #1186): the artifact-locations rule (23-class table required by
# tests/test_artifact_locations_templates.py) is embedded under the default rules-preset
# (+~3.5 KB rules; entry-file/always-loaded/roster follow). Only violating entries re-pinned.
# RE-PIN (2026-11-20, worker-control-capability 2.3): Mammouth harness-roster +4,261 B
# (B2 gated prose + B4 #1172 merge sentence). Re-measured with `measure_artifacts`; only
# the one violating entry moved.
# RE-PIN (#1217, 2026-11-23): the approved rule-doc additions
# (rules/1-generic/a2a-delegation-gates.md +1 line, branch-guard.md +9 lines)
# grow the embedded `rules` artifact and the artifacts that carry it.
# Re-measured with `measure_artifacts` (the fixture's own helper), NOT
# extrapolated: 12 violating entries moved old Ist -> measured Ist; every
# other entry stayed inside its existing tolerance. Tolerances unchanged.
# RE-PIN (2026-11-29): Opencode/always-loaded only. Re-measured with
# `python3 scripts/measure_context_repin.py --profile full` (the fixture's own
# helper), NOT extrapolated: 647615 -> 651710 (+4095). The previous pin sat 1 B
# under its ceiling (ceiling 647615 + 4096 = 651711), so its 4096 B tolerance
# reserve was exhausted. Cause is broad growth of the artifacts it carries. The
# numbers below are the *measured* sibling artifacts at re-pin time (`--profile
# full`), recorded as context for the +4095 B, not as new pins:
# entry-file 30852 -> 31055 (+203), harness-roster 618954 -> 620655 (+1701),
# orchestrator 35853 -> 36074 (+221).
# `always-loaded` is the aggregate entry-file + rules + harness-roster
# (`measure_artifacts`); `orchestrator` is a separate artifact already contained
# in `harness-roster`. The three numbers are therefore NOT additive to 651710 --
# only 31055 + 620655 does (Opencode has no `rules` artifact). Accordingly this
# dict pins only `always-loaded`: entry-file/harness-roster/orchestrator still sit
# inside their own 4096 B tolerance, so their pins stay 30852 / 618954 / 35853.
# New ceiling 651710 + 4096 = 655806, i.e. the full 4096 B tolerance reserve is
# restored. Only this one entry moved; `compact` (Opencode stays 621873) and every
# other pin/tolerance are unchanged.
# AC-26 "no silent adjustment": this re-pin is a documented measurement, not a
# policy change.
# RE-PIN (2026-11-30, PR #1399, manager 1.28.1): the #1341 post-upgrade cleanup
# step in `agent-meta-manager` (7 lines, 1,233 B rendered per roster file) grew
# every harness roster and always-loaded set past the tolerance ceiling. Measured
# with `scripts/measure_context_repin.py --profile full`, not extrapolated:
#   * always-loaded (pin -> measured; ceiling was pin + 4,096 B):
#     Claude 647,296 -> 651,542, Codex 644,402 -> 649,533,
#     KimiCode 651,663 -> 656,794, Mammouth 646,881 -> 651,963,
#     ZCode 649,528 -> 654,659 — all above the 4 KB tolerance reserve.
#   * harness-roster: Claude 623,609 -> 625,461, Codex 616,676 -> 619,413,
#     KimiCode 623,920 -> 626,657, Mammouth 619,142 -> 621,830,
#     Opencode 618,954 -> 621,912, ZCode 620,890 -> 623,627 (+1,852..+2,958).
#   * entry-file +150..+203 and the Continue/Copilot rules +70 are NOT from the
#     manager template (it renders only into the roster); they are unpinned
#     deltas inherited from the merged main (AC-26 allowlist workflow, doctor
#     mode), so the pins were already stale before #1341.
#   * pre-existing inconsistency repaired: every `always-loaded` pin sat 2,191 B
#     BELOW the sum of its own component pins (e.g. Claude 2,495 + 23,383 +
#     623,609 = 649,487 vs. pin 647,296), so the reported breach (5,131 B) was
#     larger than the real growth (~2,940 B). The table below pins the measured
#     Ist of every artifact, so component and aggregate pins now agree.
# Cutting instead of re-pinning was checked and rejected: staying under the old
# ceiling needs a cut of >=1,035 of the step's 1,233 B (~84%), which would gut
# the #1341 contract; the 150 B that `compact` alone needs would leave `full`
# red. All values below are measured, none extrapolated.
#
# RE-PIN (#1461 cycle 2, 2026-12-05, manager 2.0.1 §10b/§10c/§10d correction):
# measured with `scripts/measure_context_repin.py --profile full` (never
# extrapolated). The manager gained the skip-reason bullet, the §10c gate order
# + evidence rule and the §10d triage/`fix_owner` tables, so every roster grows:
#   * harness-roster: +4,911 B per provider (Claude 625,461 -> 630,372; Opencode
#     +4,979, Opencode/Codex entry-file +213 etc.) — above the 4 KB tolerance
#     ceiling, hence the re-pin instead of a cut (the text is a mandatory
#     contract, not slack).
#   * always-loaded: follows the roster (+5,124 B for the roster providers,
#     +5,192 for Opencode because rules and entry-file move too).
#   * orchestrator: +34 B for most providers (the §10a/§10b cross-reference),
#     Gemini +61, Opencode +102 (PAL dispatch note) — inside tolerance, re-pinned
#     for consistency so component and aggregate pins agree.
#   * Changelog: below the 4 KB tolerance for the non-roster providers
#     (Continue/Copilot/Gemini rules +186..213 B), still re-pinned.
#
# RE-PIN (#1176 waiting-handback contract, 2026-12-08, orchestrator 8.12.8,
# spec docs/specs/2026-12-08-orchestrator-handback-waiting-spec.md): measured
# with `scripts/measure_context_repin.py --profile full` (the fixture's own
# helper), never extrapolated. The new HANDOFF_STATE contract (§7 barrier
# rules, wait strategy, output contract) renders only for providers with
# `subagent-background: always` (Opencode in the matrix), so exactly one entry
# exceeds its 4 KB tolerance and is re-pinned:
#   * orchestrator: Opencode 36,176 -> 38,121 (+1,945). New ceiling
#     38,121 + 4,096 = 42,217.
# Opencode/always-loaded 658,159 -> 660,366 (+2,207) and harness-roster
# 626,891 -> 629,067 (+2,176) follow the same cause but stay inside their
# existing tolerance, so their pins are unchanged on purpose.
# #1379: the issue-lifecycle rule grew (checkbox sync on merge + repo-relative
# citation obligation), and every provider embeds it in the always-loaded
# context. Re-pinned with scripts/measure_context_repin.py (full + compact);
# per-artifact tolerances were checked by the tool before adopting the block.
# #1278: the new always-on rule report-contract (+740 B) and its lazy-table row
# grow every embedded context: +743 B on always-loaded/entry-file (Codex,
# Gemini, KimiCode, Mammouth, Opencode, ZCode, Claude/always-loaded) and
# +882..890 B on Continue/Copilot (they also write the rule into their native
# rules dir). Re-pinned with the same helper; every delta is listed there.
# RE-PIN (#1400 delivery-contract rule, 2026-12-09): measured with
# `scripts/measure_context_repin.py --profile full`, never extrapolated. The
# rule is gated on the spec/plan workflow (config/rules-presets.yaml) and is
# not delivered to the default measurement projects, so the rules pins stay at
# their previous values. The remaining deltas are the unconditional
# orchestrator pointer line and the git template edits: orchestrator +80 B,
# always-loaded/harness-roster +319 B (orchestrator +80 + git +239). AC-26
# "no silent adjustment": every value below is the measured Ist.
# RE-PIN (#1279 checkpoint/progress read side + BARRIER trigger, 2026-12-10,
# orchestrator 8.14.0 -> 8.15.0): measured with
# `scripts/measure_context_repin.py --profile full`, never extrapolated. The
# checkpointing snippet now carries the concrete `--checkpoint` BARRIER
# invocation, the writer-responsibility statement and the `--progress-report`
# read command. Exactly the nine orchestrator entries exceed their 4 KB
# tolerance and are re-pinned (+1907 B each; Codex +1912 B).
# always-loaded/harness-roster move by the same cause but stay inside their
# existing tolerance, so their pins are unchanged. No AC-26 target changed.
# RE-PIN (OMR-01..OMR-15 orchestrator model routing, 2026-12-10, orchestrator
# 8.15.0 -> 8.16.0): measured with `scripts/measure_context_repin.py --profile
# full`, never extrapolated. The `a2a-delegation-gates` rule gains the
# `payload.model_override` section (embedded in every delegating agent and in the
# shared entry files), the orchestrator gains §4a model routing and the touched
# role templates bump their versions. Every reported deviation is re-pinned so
# component and aggregate pins agree (the orchestrator pins already matched).
# The #1514 near-cap acknowledgement is raised to the measured Codex entry file
# (see NEAR_CAP_CODEX_ENTRY_BYTES).
# RE-PIN (#1113, ask-user guide): the orchestrator template gained the gated
# ask-user guide; only Opencode/orchestrator crossed its 4 KB tolerance
# (40108 -> 41581, measured with `scripts/measure_context_repin.py`). Every
# other reported deviation stayed within tolerance and is not re-pinned here.
# RE-PIN (#960 model_range §4 paragraph, 2026-12-14): the orchestrator template
# documents the §4 model_range tier bracket as one unconditional paragraph and
# bumps 8.18.0 -> 8.19.0; only Opencode/orchestrator crossed its 4 KB tolerance
# (41581 -> 42744, measured with `scripts/measure_context_repin.py`). Every
# other reported deviation stayed within tolerance and is not re-pinned here.
# RE-PIN (#885 template-auditor role update): the role template gains the measured
# guard state, the audit-evidence path (kind: template) and the canonical report
# sentence, growing every harness roster/always-loaded set by ~1,238 B rendered.
# Only Opencode/always-loaded crossed its 4 KB tolerance (666,908 -> 671,998,
# measured by the failing test_context_budgets run); compact and every other
# artifact stayed within tolerance and is not re-pinned here.
# RE-PIN (#1211 issue-conventions default flip, 2026-12-15): the four
# issue-creating role renders (feedback, meta-feedback, bug-feature-analyzer,
# git) now carry the taxonomy blocks instead of the deleted legacy tables.
# Only Opencode/harness-roster crossed its 4 KB tolerance (633293 -> 637602,
# measured with `scripts/measure_context_repin.py`); every other reported
# deviation stayed within tolerance and is not re-pinned here.
# RE-PIN (#957 pr templates, 2026-12-16): the agent templates gained the
# pr-template rule references (git/release), the manager §7b PR-template
# proposal workflow and the meta-feedback labels. Measured with
# `scripts/measure_context_repin.py` (full and compact), not extrapolated; only
# the always-loaded/harness-roster entries exceeding tolerance are re-pinned
# (Claude, Codex, KimiCode, Mammouth, ZCode), every other reported deviation
# stayed within tolerance and is not re-pinned here.
# RE-PIN (delegation-first orchestrator 8.20.0 / explorer 1.6.0, 2026-12-17):
# measured with `scripts/measure_context_repin.py --profile full`, never
# extrapolated. The orchestrator template gains the gated
# `### 1a. Delegation-first — Direct-Read Policy` section plus the §6 briefing
# (all providers), the explorer template gains the `## 1. Briefing intake`
# block. Every reported deviation is listed below (complete); only the entries
# flagged `EXCEEDS_TOLERANCE` are re-pinned, every other deviation stays
# inside its tolerance and is left unchanged on purpose:
#   * orchestrator (all nine re-pinned): Claude 38,349 -> 40,700 (+2,351),
#     Codex 38,286 -> 40,242 (+1,956), Continue 44,385 -> 46,349 (+1,964),
#     Copilot 44,256 -> 46,218 (+1,962), Gemini 45,766 -> 48,110 (+2,344),
#     KimiCode 38,898 -> 40,863 (+1,965), Mammouth 37,269 -> 39,251 (+1,982),
#     Opencode 42,744 -> 44,390 (+1,646), ZCode 37,537 -> 39,498 (+1,961).
#   * Opencode always-loaded 671,998 -> 676,243 (+4,245), harness-roster
#     637,602 -> 643,269 (+5,667) — both re-pinned. Besides the delegation-first
#     growth they absorb inherited unpinned #957 roster drift (Opencode was not
#     re-pinned at #957 because the delta stayed inside its 4 KB cap).
#   * harness-roster (six roster providers, inside tolerance, pins unchanged):
#     Claude 640,436 -> 642,874 (+2,438), Codex 634,009 -> 636,446 (+2,437),
#     KimiCode 641,243 -> 643,684 (+2,441), Mammouth 636,434 -> 638,874 (+2,440),
#     ZCode 638,213 -> 640,650 (+2,437).
#   * always-loaded (inside tolerance, pins unchanged): Claude 669,347 ->
#     671,785 (+2,438), Codex 666,049 -> 668,486 (+2,437), KimiCode 673,299 ->
#     675,740 (+2,441), Mammouth 668,486 -> 670,926 (+2,440), ZCode 671,164 ->
#     673,601 (+2,437).
#   * pre-existing stale pins (NOT caused by delegation-first; rules/ and the
#     role frontmatter descriptions are unchanged since #957): rules Claude
#     26,094 -> 26,338 (+244), Continue 29,955 -> 29,711 (-244), Copilot 29,674
#     -> 29,430 (-244); Continue/always-loaded 30,398 -> 30,154 (-244),
#     Copilot/always-loaded 39,937 -> 40,317 (+380); full entry-file Codex
#     32,683 -> 32,040 (-643), Gemini 41,325 -> 40,682 (-643), KimiCode 32,696
#     -> 32,056 (-640), Mammouth 32,693 -> 32,052 (-641), Opencode 33,615 ->
#     32,974 (-641), ZCode 33,595 -> 32,951 (-644). All inside tolerance.
# RE-PIN (#1004 Phase 1 planner plan contract, 2026-12-20, planner 1.7.1 ->
# 1.8.0): measured with `scripts/measure_context_repin.py --profile full`,
# never extrapolated. The template's §3 rewrite (ten mandatory task fields,
# three mandatory sections, extended task overview, precedence rules) adds
# 2,246 B to the rendered planner, which lands in every roster. Only the
# `EXCEEDS_TOLERANCE` entries are re-pinned; the rest stays inside tolerance on
# purpose:
#   * always-loaded + harness-roster re-pinned (Claude, Codex, KimiCode,
#     Mammouth, ZCode): always-loaded Claude 669,347 -> 674,062 (+4,715), Codex
#     666,049 -> 670,763 (+4,714), KimiCode 673,299 -> 678,017 (+4,718),
#     Mammouth 668,486 -> 673,203 (+4,717), ZCode 671,164 -> 675,878 (+4,714);
#     harness-roster Claude 640,436 -> 645,120 (+4,684), Codex 634,009 ->
#     638,692 (+4,683), KimiCode 641,243 -> 645,930 (+4,687), Mammouth 636,434
#     -> 641,120 (+4,686), ZCode 638,213 -> 642,896 (+4,683). Each total is the
#     planner delta (+2,246) plus the documented #957 roster drift (+2,438)
#     that stayed inside tolerance until now.
#   * Opencode inside tolerance, pins unchanged: always-loaded 676,243 ->
#     678,520 (+2,277), harness-roster 643,269 -> 645,515 (+2,246). Opencode
#     was re-pinned at delegation-first and therefore carries no inherited
#     drift.
#   * rules Claude 26,094 -> 26,369 (+275) and the pre-existing stale entry-file
#     / rules entries above are unchanged and stay inside tolerance.
# RE-PIN (#1523 P0a, new role `plugin-lifecycle-manager`, 2026-12-21): measured
# with `scripts/measure_context_repin.py --profile full`, never extrapolated.
# A new role template is rendered into every project, so its rendered body
# (5,235 B incl. the auto_commit block) lands in each `harness-roster` and, via
# entry-file + rules + roster, in `always-loaded`. The 4 KB tolerance cap
# (`TOLERANCE_MAX_BYTES`) cannot absorb a 5.1 KB role: trimming the template to
# fit the old ceiling would have required gutting the role (a `harness-roster`
# entry is a whole agent file, not prose we can compress to ~1.8 KB). Only the
# `EXCEEDS_TOLERANCE` entries are re-pinned; everything else stays inside
# tolerance on purpose:
#   * always-loaded: Claude 674,062 -> 679,209 (+5,147), Codex 670,763 ->
#     675,873 (+5,110), KimiCode 678,017 -> 683,200 (+5,183), Mammouth
#     673,203 -> 678,362 (+5,159), Opencode 676,243 -> 683,668 (+7,425), ZCode
#     675,878 -> 681,020 (+5,142).
#   * harness-roster: Claude 645,120 -> 650,267 (+5,147), Codex 638,692 ->
#     643,802 (+5,110), KimiCode 645,930 -> 651,113 (+5,183), Mammouth 641,120
#     -> 646,279 (+5,159), Opencode 643,269 -> 650,663 (+7,394), ZCode 642,896
#     -> 648,038 (+5,142).
#     Opencode carries the documented inherited +2,246 B #957 drift (it was not
#     re-pinned then because it was inside tolerance); that drift is now
#     absorbed by the pin instead of staying latent.
#   * pre-existing stale entry-file pins (unchanged since #957, inside
#     tolerance, NOT re-pinned): Codex -612, KimiCode -609, Mammouth -610,
#     Opencode -610, ZCode -613.
# RE-PIN #1004 part F (planner read-only Bash allowlist + orchestrator resume
# section): only Opencode exceeded tolerance and is re-pinned; every other entry
# stays inside tolerance and keeps its pin (the same policy as the rounds
# above). Measured with this harness (`scripts/measure_context_repin.py`):
#   * Opencode/always-loaded 676,243 -> 681,056 (+4,813) and harness-roster
#     643,269 -> 648,051 (+4,782). The delta splits into +2,189/+2,158 of
#     INHERITED drift already present at the branch base 97d5794d (re-measured
#     from a clean `git archive` of that commit: 678,432 / 645,427) and
#     +2,624 of #1004 growth (planner allowlist + orchestrator `PLAN_RESUME`).
#     On its own that growth is inside tolerance; it only breaches on top of
#     the inherited part. The inherited part is re-pinned, not inherited
#     silently.
#   * orchestrator, every provider (+1, Opencode +275 from the inlined rules):
#     inside tolerance, pins unchanged, as are Claude/Codex/KimiCode/Mammouth/
#     ZCode always-loaded + harness-roster (+2,349..+2,356 of #1004 growth).
# RE-PIN (W0b Hermes provider target, 2026-12-21, review CI): the tenth registry
# provider joins both profiles. Hermes is profile-based: `context_file: null`
# declares "no repo context file", so the measurement project has no
# entry-file/always-loaded/harness-roster artifact and no rules channel -- only
# `orchestrator` is rendered and pinned. Measured with a one-off run over the
# suite's own seams (`_make_project` for full,
# `render_into_work_dir(..., profile="compact")` for compact), never
# extrapolated: full 46,967 B, compact 40,146 B. No other pin moved, so the
# existing nine providers stay byte-identical (AC-01). AC-26 "no silent
# adjustment": this is a first measurement for a new provider, not a policy change.
# MERGE RE-PIN (#1670 re-merge of main b57b298d / W0b into #1523 P0a,
# 2026-12-21): measured with `scripts/measure_context_repin.py --profile full`
# on the **merged** tree, never extrapolated -- the conflicting merge left the
# pin table with mixed provenance (some rows from the #1523 re-pin, some from
# main), so every deviation was re-measured instead of reasoned about. Only the
# `EXCEEDS_TOLERANCE` entries are re-pinned, same policy as the rounds above:
#   * always-loaded: KimiCode 678,017 -> 685,556 (+7,539), Mammouth 673,203 ->
#     680,711 (+7,508), Opencode 681,056 -> 686,292 (+5,236), ZCode 675,878 ->
#     683,376 (+7,498).
#   * harness-roster: KimiCode 645,930 -> 653,469, Mammouth 641,120 -> 648,628,
#     Opencode 648,051 -> 653,287, ZCode 642,896 -> 650,394 (same deltas as
#     always-loaded; a roster entry is one whole rendered agent file).
#   * inside tolerance, pins unchanged: Claude 679,209 -> 681,565 (+2,356),
#     Codex 675,873 -> 678,222 (+2,349), the orchestrator rows (+1 KimiCode; +28
#     KimiCode, +178 Continue/Copilot/Gemini/Hermes; +275 Opencode from the
#     inlined rules) and the rules/entry-file deltas.
# RE-PIN (combined 7-issue tree: #1713 #1707 #1700 #1681 #1685 #1683 #1675,
# 2026-12-22): measured fresh with `scripts/measure_context_repin.py --profile
# full`, never extrapolated. The rule/agent text growth from the fixes moves
# the rules artifact and the aggregates that embed it. Only the
# `EXCEEDS_TOLERANCE` entries are re-pinned; everything else stays inside
# tolerance on purpose:
#   * rules: Claude 26,094 -> 26,867 (+773).
#   * harness-roster: Claude 650,267 -> 655,231 (+4,964), Codex 643,802 ->
#     648,759 (+4,957).
#   * always-loaded: Claude 679,209 -> 684,708 (+5,499), Codex 675,873 ->
#     681,365 (+5,492), Continue 30,398 -> 31,043 (+645), Copilot 39,937 ->
#     41,000 (+1,063).
#   * inside tolerance, pins unchanged: KimiCode/Mammouth/Opencode/ZCode
#     always-loaded +3,141..+3,149 and harness-roster +2,606..+2,614, Continue/
#     Copilot rules (+465/+285), entry-file deltas (-78..+180), orchestrator
#     (+1..+275) and Gemini/Hermes deltas.
#   * NEAR_CAP_CODEX_ENTRY_BYTES raised to the measured Codex entry file
#     (32,606 B) — see the #1514 block below.
# RE-PIN (model library, agent-meta-manager 2.3.0 section 8d, 2026-12-23):
# measured fresh with `scripts/measure_context_repin.py --profile full`. Only
# the `EXCEEDS_TOLERANCE` entries are re-pinned; the rest stays in tolerance.
#   * KimiCode: always-loaded 685,556 -> 691,053, harness-roster 653,469 -> 659,117.
#   * Mammouth: always-loaded 680,711 -> 685,184, harness-roster 648,628 -> 653,252.
#   * Opencode: always-loaded 686,292 -> 690,793, harness-roster 653,287 -> 657,911.
#   * ZCode: always-loaded 683,376 -> 688,865, harness-roster 650,394 -> 656,034.
# RE-PIN (release defaults, release 1.15.0 + default `advisory` checklist, 2026-12-23):
# measured fresh with `scripts/measure_context_repin.py --profile full`. The
# release agent grows by ~6.6 KB per provider; only the `EXCEEDS_TOLERANCE`
# entries are re-pinned.
#   * Claude: always-loaded 684,708 -> 693,653, harness-roster 655,231 -> 664,834.
#   * Codex: always-loaded 681,365 -> 690,142, harness-roster 648,759 -> 658,222.
#   * KimiCode: always-loaded 691,053 -> 697,622, harness-roster 659,117 -> 665,686.
#   * Mammouth: always-loaded 685,184 -> 691,753, harness-roster 653,252 -> 659,821.
#   * Opencode: always-loaded 690,793 -> 697,362, harness-roster 657,911 -> 664,480.
#   * ZCode: always-loaded 688,865 -> 695,434, harness-roster 656,034 -> 662,603.
# RE-PIN (local model routing D9/D10/D11, 2026-12-27, orchestrator 8.22.0):
# measured fresh with `scripts/measure_context_repin.py --profile full`. The
# orchestrator gains the D10 §4b runtime instructions, D9 write verification
# and D11 default-on spawn-limit block/counters (~19.7-20.0 KB), which also
# grows every harness roster and always-loaded context. Only the
# `EXCEEDS_TOLERANCE` entries are re-pinned; the rest stays inside tolerance.
#   * orchestrator (all nine re-pinned): Claude 40,700 -> 60,442, Codex
#     40,242 -> 59,978, Continue 46,349 -> 66,243, Copilot 46,218 -> 66,137,
#     Gemini 48,110 -> 67,794, Hermes 46,967 -> 66,861, KimiCode 40,863 ->
#     60,632, Mammouth 39,251 -> 58,979, Opencode 44,390 -> 64,392, ZCode
#     39,498 -> 59,240.
#   * always-loaded + harness-roster (Claude, Codex, KimiCode, Mammouth,
#     Opencode, ZCode):
#     always-loaded Claude 693,653 -> 713,527, Codex 690,142 -> 710,016,
#     KimiCode 697,622 -> 717,496, Mammouth 691,753 -> 711,627, Opencode
#     697,362 -> 717,236, ZCode 695,434 -> 715,308; harness-roster Claude
#     664,834 -> 684,709, Codex 658,222 -> 678,097, KimiCode 665,686 ->
#     685,561, Mammouth 659,821 -> 679,696, Opencode 664,480 -> 684,355,
#     ZCode 662,603 -> 682,478.
# RE-PIN (#1674, orchestrator 8.23.0 -> 8.24.0 + developer 4.9.1 -> 4.10.0, 2026-12-30):
# measured fresh with `scripts/measure_context_repin.py --profile full` and
# `--profile compact`. The orchestrator gains the worker commit-refusal
# sentence, the refused-commit Direct-Dispatch note and the auto_commit
# refusal-fallback line (~1.6 KB); only the over-tolerance orchestrator pins
# are re-pinned (full: Claude, Codex, Copilot, Hermes, KimiCode, Mammouth,
# Opencode, ZCode; compact: all ten providers).
# RE-PIN (#1773, orchestrator 8.22.0 -> 8.23.0, 2026-12-30):
# measured fresh with `scripts/measure_context_repin.py --profile full`.
# The orchestrator gains the §1a no-micro-spawn/reuse/batching/boundary
# bullets (~1.1 KB); only the two providers that exceed tolerance are
# re-pinned: Continue/orchestrator 66,243 -> 68,692 and Gemini/orchestrator
# 67,794 -> 70,243. All other providers stay inside tolerance.
# RE-PIN (#1767, native ask-user default, 2026-12-30):
# measured fresh with `scripts/measure_context_repin.py --profile full`.
# New rule `ask-user-default` + references grow the rules artifacts and the
# Hermes entry-file (no skills channel, rule embedded); only over-tolerance
# pins are re-pinned (Claude/rules, Continue/always-loaded+rules,
# Copilot/always-loaded+rules, Hermes/always-loaded+entry-file).
_IST_FULL: Dict[str, Dict[str, int]] = {
    "Claude": {"always-loaded": 713527, "entry-file": 2573, "harness-roster": 684709, "orchestrator": 63997, "rules": 28417},
    "Codex": {"always-loaded": 710016, "entry-file": 32683, "harness-roster": 678097, "orchestrator": 62891},
    "Continue": {"always-loaded": 32038, "entry-file": 443, "orchestrator": 68692, "rules": 31595},
    "Copilot": {"always-loaded": 42303, "entry-file": 10887, "orchestrator": 69045, "rules": 31322},
    "Gemini": {"always-loaded": 41325, "entry-file": 41325, "orchestrator": 71707},
    # RE-PIN (#1794, spec/plan gate prompt wave, orchestrator 8.26.0): measured
    # fresh with `scripts/measure_context_repin.py --profile full`. The
    # orchestrator gains the 6-step chain, write-ban/delegation/recovery block
    # and completion contract fields (+~1.0-1.5 KB). Only the over-tolerance
    # entry is re-pinned: Gemini/orchestrator 70,243 -> 71,707. Compact stays
    # inside tolerance at 65,057 vs pin 64,052.
    # RE-PIN (W0b Hermes provider target, 2026-12-21, updated Batch 6): Hermes
    # gained context_file AGENTS.md + skills capability (#1701/#1702), so it now
    # renders an entry-file/always-loaded context in addition to the orchestrator.
    # Measured with the fixture's own seams, never extrapolated.
    "Hermes": {"always-loaded": 34579, "entry-file": 34579, "orchestrator": 69954},
    "KimiCode": {"always-loaded": 717496, "entry-file": 32696, "harness-roster": 685561, "orchestrator": 63540},
    "Mammouth": {"always-loaded": 711627, "entry-file": 32693, "harness-roster": 679696, "orchestrator": 61887},
    "Opencode": {"always-loaded": 717236, "entry-file": 33615, "harness-roster": 684355, "orchestrator": 65973},
    "ZCode": {"always-loaded": 715308, "entry-file": 33595, "harness-roster": 682478, "orchestrator": 62148},
}


def _ceiling(ist: int) -> int:
    return ist + min(TOLERANCE_MAX_BYTES, max(TOLERANCE_MIN_BYTES, int(ist * TOLERANCE_RATIO)))


FULL_BUDGET_CEILINGS: Dict[str, Dict[str, int]] = {
    provider: {artifact: _ceiling(size) for artifact, size in artifacts.items()}
    for provider, artifacts in _IST_FULL.items()
}


def check_ceilings(report: Mapping[str, Mapping], ceilings: Mapping[str, Mapping[str, int]]) -> List[str]:
    """Return violation messages for artifacts above their ceiling or without one."""
    violations = []
    for provider, artifacts in report.items():
        for artifact, stat in artifacts.items():
            limit = (ceilings.get(provider) or {}).get(artifact)
            if limit is None:
                violations.append(f"{provider}/{artifact}: no ceiling pinned")
            elif stat["bytes"] > limit:
                violations.append(f"{provider}/{artifact}: {stat['bytes']} > {limit} bytes")
    return violations


@pytest.fixture(scope="module")
def measured(tmp_path_factory):
    root = tmp_path_factory.mktemp("budgets")
    mappings = cr.merge_provider_mappings(
        load_providers_config(REPO_ROOT, {}), load_provider_capabilities(REPO_ROOT))
    projects = {p: _make_project(root, p) for p in ALL_PROVIDERS}
    return projects, mappings


def _measure(projects, mappings) -> dict:
    report: dict = {}
    for provider, project in projects.items():
        report.update(cr.measure_artifacts(project, [provider], mappings))
    return report


def test_ac07_every_registered_provider_has_ceilings():
    assert tuple(sorted(FULL_BUDGET_CEILINGS)) == ALL_PROVIDERS


def test_ac07_full_profile_within_ceilings(measured):
    projects, mappings = measured
    assert check_ceilings(_measure(projects, mappings), FULL_BUDGET_CEILINGS) == []


def test_ac07_inflated_artifact_exceeds_ceiling(measured):
    """Meta-test: really growing a rendered artifact makes the check fail."""
    projects, mappings = measured
    provider = ALL_PROVIDERS[0]
    caps = mappings[provider]
    target = projects[provider] / caps["agents_dir"] / ("orchestrator" + (caps.get("agent_ext") or ".md"))
    original = target.read_bytes()
    # Inflate against the PINNED ceiling, not `_ceiling(len(original))`: after the
    # phase-1 slimming the artifact is smaller than its pinned Ist, so its own
    # tolerance ceiling sits below the pin and would not trip the check.
    limit = FULL_BUDGET_CEILINGS[provider]["orchestrator"]
    try:
        target.write_bytes(original + b"x" * (limit - len(original) + 1))
        violations = check_ceilings(_measure(projects, mappings), FULL_BUDGET_CEILINGS)
    finally:
        target.write_bytes(original)
    assert any(v.startswith(f"{provider}/orchestrator:") for v in violations), violations
    assert check_ceilings(_measure(projects, mappings), FULL_BUDGET_CEILINGS) == []


def test_ac07_missing_ceiling_is_a_violation():
    report = {"Alpha": {"entry-file": {"bytes": 1}}}
    assert check_ceilings(report, {}) == ["Alpha/entry-file: no ceiling pinned"]


# ---------------------------------------------------------------------------
# Profile `compact` (QG-4). `compact` is opt-in and unverified (IC-36); the
# pins below are measurements/targets, never a verification claim.
# ---------------------------------------------------------------------------

# Ist-values in bytes of the rendered `compact` matrix, measured with the shared
# render seam ``context_report.render_into_work_dir(..., profile="compact")``
# plus ``measure_artifacts`` (same basis as ``_IST_FULL``). Data table, not a
# target: the ceiling is Ist + tolerance and guards against growth.
# Re-pinned in Task 30 (2e.4) together with ``_IST_FULL``: the `agent-meta-manager`
# section ``## 10c. Optimizer-Vorschläge anwenden (Advisory Mode)`` adds ~2.3 KB
# to every provider roster (2,346 B in the Claude render, measured), and the pins
# left by the Phase-2 tasks 2e.2/2e.3 (registration of ``meta-optimizer``) were
# stale at HEAD (the gate was already red before this task, e.g. Claude/harness-roster
# 534,875 B vs. ceiling 532,390 B). Measured values, not extrapolated.
# The polish round of Task 30 (2e.4) adds the §13 reference to the §10c "No manual
# edit" rule: +17 B on every provider roster and on the always-loaded set.
#
# ABSORBED DELTAS OF THIS RE-PIN (measured, not extrapolated — HEAD pin -> measured Ist).
# Complete for this profile as well: every artifact with a non-zero delta is named
# below. A later re-pin must nevertheless re-measure EVERY artifact — this list
# documents THIS re-pin, it is not a maintenance promise.
#   * harness-roster (the `meta-optimizer` registration + the new §10c section):
#     Claude 528,294 -> 537,222 (+8,928), Codex 522,159 -> 531,078 (+8,919),
#     KimiCode 529,039 -> 537,997 (+8,958), Mammouth 525,127 -> 534,094 (+8,967),
#     Opencode 524,707 -> 533,661 (+8,954), ZCode 526,417 -> 535,333 (+8,916).
#   * always-loaded: Claude +8,841, Codex +2,698, Continue -50, Copilot -29,
#     Gemini -96, KimiCode +2,737, Mammouth +2,746, Opencode +2,732, ZCode +2,675.
#   * orchestrator: Continue 31,836 -> 31,991 (+155), Copilot 31,710 -> 31,865 (+155),
#     Gemini 32,584 -> 32,739 (+155) — the `meta-optimizer` routing rows;
#     Claude 32,450 -> 31,551 (-899), Codex 31,967 -> 31,067 (-900),
#     KimiCode 33,159 -> 32,277 (-882), Mammouth 31,755 -> 30,856 (-899),
#     Opencode 32,112 -> 31,213 (-899), ZCode 31,981 -> 31,082 (-899) — pre-existing
#     compact-profile drift (the compact orchestrator is the slimmed one), not a
#     Task-30 effect.
#   * entry-file: Codex/KimiCode/Mammouth/Opencode/ZCode -6,221..-6,241 B each (the
#     compact entry file no longer embeds the provider agent table), Continue
#     374 -> 358 (-16), Copilot 9,468 -> 9,457 (-11), Gemini 10,108 -> 10,012 (-96),
#     Claude 2,530 -> 2,461 (-69).
#   * rules: Claude 17,286 -> 17,268 (-18), Continue 20,174 -> 20,140 (-34),
#     Copilot 19,954 -> 19,936 (-18); Gemini writes no rules artifact in `compact`.
# Re-pinned after Task 31 (2e.5) for the orchestrator ONLY.
#
# ABSORBED DELTAS OF THIS RE-PIN (measured, not extrapolated — old Ist -> new Ist).
# Task 31 (2e.5, IC-27/AC-90): mandatory orchestrator preview gate §3a adds exactly
# +1258 B to the compact orchestrator on every provider (old Ist -> new Ist:
# Claude 31551->32809, Codex 31067->32325, Continue 31991->33249,
# Copilot 31865->33123, Gemini 32739->33997, KimiCode 32277->33535,
# Mammouth 30856->32114, Opencode 31213->32471, ZCode 31082->32340).
# No other compact artifact changes: entry-file and rules are unchanged. The
# orchestrator is part of `harness-roster` (all agent files) and hence of
# `always-loaded`, so those two aggregates also measure +1258 B for Claude, Codex,
# KimiCode, Mammouth, Opencode and ZCode just above; their pins stay unchanged on
# purpose because the ceilings' tolerance absorbs the delta.
# AC-26 size TARGETS are unchanged and remain ESTIMATE data / unmet (opt-in,
# unverified). Re-pinned from measured Ist, not extrapolated.
# RE-PIN (literature evidence gates, review round 2): eight new review roles registered (roster +85 KB, orchestrator +5.9 KB, agent-table rows +864 B)
# Absorbed deltas of this re-pin (measured, not extrapolated):
#   * Claude/always-loaded: 556951 -> 638601 (+81650)
#   * Claude/harness-roster: 537222 -> 618872 (+81650)
#   * Claude/orchestrator: 32809 -> 34031 (+1222)
#   * Codex/always-loaded: 534491 -> 615200 (+80709)
#   * Codex/harness-roster: 531078 -> 611787 (+80709)
#   * Codex/orchestrator: 32325 -> 33547 (+1222)
#   * Continue/orchestrator: 33249 -> 34621 (+1372)
#   * Copilot/always-loaded: 29393 -> 30823 (+1430)
#   * Copilot/entry-file: 9457 -> 10887 (+1430)
#   * Copilot/orchestrator: 33123 -> 34495 (+1372)
#   * Gemini/always-loaded: 10012 -> 10948 (+936)
#   * Gemini/entry-file: 10012 -> 10948 (+936)
#   * Gemini/orchestrator: 33997 -> 35369 (+1372)
#   * KimiCode/always-loaded: 541420 -> 623340 (+81920)
#   * KimiCode/harness-roster: 537997 -> 619917 (+81920)
#   * KimiCode/orchestrator: 33535 -> 34923 (+1388)
#   * Mammouth/always-loaded: 537515 -> 618639 (+81124)
#   * Mammouth/harness-roster: 534094 -> 615218 (+81124)
#   * Mammouth/orchestrator: 32114 -> 33336 (+1222)
#   * Opencode/always-loaded: 537142 -> 618177 (+81035)
#   * Opencode/harness-roster: 533661 -> 614696 (+81035)
#   * Opencode/orchestrator: 32471 -> 33692 (+1221)
#   * ZCode/always-loaded: 539659 -> 621213 (+81554)
#   * ZCode/harness-roster: 535333 -> 616887 (+81554)
#   * ZCode/orchestrator: 32340 -> 33562 (+1222)
# RE-PIN (literature round 2 follow-up, fixes A-F, 2026-10-26): measured, not extrapolated.
# The compact orchestrator carries no agent table, so A (name-only exclusion) is 0 B here;
# the only compact deltas are C/D role text plus the pre-existing 17 B tmp-sink drift.
# Absorbed deltas (old pin -> measured Ist):
#   * harness-roster, six roster providers: -143 B each (Claude 618872 -> 618729,
#     Codex 611787 -> 611644, KimiCode 619917 -> 619774, Mammouth 615218 -> 615075,
#     Opencode 614696 -> 614553, ZCode 616887 -> 616744) = -126 role text -17 pre-existing.
#   * always-loaded: the same -143 B for those six (Claude 638601 -> 638458,
#     Codex 615200 -> 615057, KimiCode 623340 -> 623197, Mammouth 618639 -> 618496,
#     Opencode 618177 -> 618034, ZCode 621213 -> 621070).
#   * entry-file, rules and orchestrator: unchanged on every provider (0 B).
# RE-PIN (literature evidence gates, review round 2): one evidence-gate rule per role in eight role templates (+7,228 B roster, +1,258 B orchestrator)
# Absorbed deltas of this re-pin (measured, not extrapolated):
#   * Claude/always-loaded: 556951 -> 564179 (+7228)
#   * Claude/harness-roster: 537222 -> 544450 (+7228)
#   * Codex/always-loaded: 534491 -> 541719 (+7228)
#   * Codex/harness-roster: 531078 -> 538306 (+7228)
#   * KimiCode/always-loaded: 541420 -> 548648 (+7228)
#   * KimiCode/harness-roster: 537997 -> 545225 (+7228)
#   * Mammouth/always-loaded: 537515 -> 544743 (+7228)
#   * Mammouth/harness-roster: 534094 -> 541322 (+7228)
#   * Opencode/always-loaded: 537142 -> 544386 (+7244)
#   * Opencode/harness-roster: 533661 -> 540905 (+7244)
#   * ZCode/always-loaded: 539659 -> 546887 (+7228)
#   * ZCode/harness-roster: 535333 -> 542561 (+7228)
# RE-PIN (merge of origin/main, tmp-sink injection; 2026-10-25) — measured, not
# extrapolated. Same cause as the `full` re-pin above; non-zero deltas only:
#   * harness-roster: Claude 544450 -> 544434 (-16), Codex 538306 -> 538290 (-16),
#     KimiCode 545225 -> 545209 (-16), Mammouth 541322 -> 541306 (-16),
#     Opencode 540905 -> 540888 (-17), ZCode 542561 -> 542545 (-16).
#   * always-loaded: Claude 564179 -> 564163 (-16), Codex 541719 -> 541703 (-16),
#     KimiCode 548648 -> 548632 (-16), Mammouth 544743 -> 544727 (-16),
#     Opencode 544386 -> 544369 (-17), ZCode 546887 -> 546871 (-16).
#   * orchestrator: Opencode 32471 -> 32470 (-1). Every other artifact unchanged.
# MERGE RE-PIN (main bb92039f / #1013 into the literature-round-2 branch / #1015,
# 2026-10-26): measured on the merged tree, not merged arithmetically. Against the main
# pin the merged compact tree absorbs #1015's roles and A-F: roster/always-loaded
# Claude +80,266 (544,434 -> 624,700), Codex +79,325, KimiCode +80,536,
# Mammouth +79,740, Opencode +79,636, ZCode +80,170; orchestrator +1,222 (most
# providers; +1,372 Continue/Copilot/Gemini, +1,388 KimiCode); Copilot entry-file
# +1,430, Gemini entry-file +936; all other artifacts unchanged.
# Against the branch pin the merged tree adds exactly #1013's evidence gates: +5,971 B
# roster/always-loaded on the six roster providers, nothing else changes.
# RE-PIN (wave 3 PR A, `rules/1-generic/branch-guard.md` item 5, 2026-10-29): measured with
# `render_into_work_dir(..., profile="compact")` + `measure_artifacts`, not derived
# arithmetically. Exactly ONE pin of this table is re-pinned, because exactly one entry
# actually fails: `test_compact_profile_within_ceilings` — and
# `test_compact_inflated_artifact_exceeds_ceiling`, which re-asserts the same table after
# restoring the inflated artifact — report `Claude/rules: 17650 > 17613`.
#   * Claude/rules 17,268 -> 17,650 (+382, the item-5 text).
# The other measured compact deltas stay inside the existing tolerance, so their pins stay
# unchanged on purpose (same practice as the Task-31 block above): Continue/rules
# 20,140 -> 20,522 (+382, ceiling 20,542), Copilot/rules 19,936 -> 20,318 (+382, ceiling
# 20,334), Continue/always-loaded 20,498 -> 20,880, Copilot/always-loaded 30,823 -> 31,205,
# Claude/always-loaded 644,429 -> 644,817 (+382 rules +6 roster), and harness-roster +6 B on
# the six roster providers (Claude 624,700 -> 624,706, Codex 617,615 -> 617,621, KimiCode
# 625,745 -> 625,751, Mammouth 621,046 -> 621,052, Opencode 620,524 -> 620,530, ZCode
# 622,715 -> 622,721 = same pre-existing pin drift as in the `full` table, not an item-5
# effect). entry-file, orchestrator and the shared multi-provider AGENTS.md (12,193 B) are
# unchanged.
# RE-PIN (2026-11-02, manager §18 "Test environments" recipe): measured with
# `render_into_work_dir(..., profile="compact")` + `measure_artifacts`, not derived
# arithmetically. Same cause as the `full` re-pin: the manager recipe enters every agent
# file (+4,605/+4,606 B per roster provider). This re-pin also absorbs the item-5 rule
# growth that the wave-3 block above deliberately left inside the tolerance (+382 B on
# Claude/Continue/Copilot `rules` and on their `always-loaded`), plus the +1 B
# branch-guard drift of 0068d18f. Complete list of non-zero deltas (old pin -> Ist):
#   * harness-roster, six roster providers: Claude 624,700 -> 629,305 (+4,605), Codex
#     617,615 -> 622,221 (+4,606), KimiCode 625,745 -> 630,350 (+4,605), Mammouth
#     621,046 -> 625,651 (+4,605), Opencode 620,524 -> 625,129 (+4,605), ZCode
#     622,715 -> 627,320 (+4,605).
#   * rules: Claude 17,650 -> 17,651 (+1), Continue 20,140 -> 20,523 (+383 = item-5
#     +382 absorbed here +1), Copilot 19,936 -> 20,319 (+383, same).
#   * always-loaded: Claude 644,429 -> 649,417 (+4,988 = roster +4,605 plus the
#     previously unabsorbed +382 rules and +1), Codex 621,028 -> 625,634 (+4,606),
#     KimiCode 629,168 -> 633,773 (+4,605), Mammouth 624,467 -> 629,072 (+4,605),
#     Opencode 624,005 -> 628,610 (+4,605), ZCode 627,041 -> 631,646 (+4,605);
#     Continue 20,498 -> 20,881 (+383), Copilot 30,823 -> 31,206 (+383).
#   * entry-file, orchestrator and the shared multi-provider AGENTS.md (12,193 B,
#     re-measured): unchanged on every provider.
# RE-PIN (issue #1157, orchestrator 8.10.0 -> 8.11.0, 2026-11-06): measured with
# `render_into_work_dir(..., profile="compact")` + `measure_artifacts` (same fixture code),
# not derived arithmetically. Exactly the nine entries that fail are re-pinned — the
# `orchestrator` of every provider (worker-control text, BARRIER step 6, hand-back line):
#   * orchestrator: Claude 34,031 -> 34,792 (+761 = +736 text +25 frontmatter
#     `SendMessage`/`TaskStop`), Codex 33,547 -> 34,283, Continue 34,621 -> 35,357,
#     Copilot 34,495 -> 35,231, Gemini 35,369 -> 36,105, KimiCode 34,923 -> 35,659,
#     Mammouth 33,336 -> 34,072, Opencode 33,692 -> 34,428, ZCode 33,562 -> 34,298 (+736 each).
# Measured deltas left inside the existing tolerance on purpose (pins unchanged): rules
# +307 B (a2a gate-3 sentence + depth row) on Claude 17,651 -> 17,958, Continue
# 20,523 -> 20,830, Copilot 20,319 -> 20,626; entry-file +76 B on the six AGENTS.md
# providers and Copilot +18 B; harness-roster/always-loaded follow the orchestrator growth.
# MERGE RE-PIN (main #1151 G1 into #1157, 2026-11-07): measured with
# `render_into_work_dir(..., profile="compact")` + `measure_artifacts` on the merged tree.
# Same cause as the `full` merge re-pin (rules +307 B #1157 + 250 B G1 = +557 B; the compact
# AGENTS.md carries +76 B #1157 + 250 B G1 = +326 B). Exactly the eleven failing entries:
#   * rules: Claude 17,651 -> 18,208, Continue 20,523 -> 21,080, Copilot 20,319 -> 20,876.
#   * entry-file: Codex 3,413 -> 3,739, Gemini 10,948 -> 11,274, KimiCode 3,423 -> 3,749,
#     Mammouth 3,421 -> 3,747, Opencode 3,481 -> 3,807, ZCode 4,326 -> 4,652.
#   * always-loaded: Continue 20,881 -> 21,438, Gemini 10,948 -> 11,274.
# Left inside the tolerance (pins unchanged): orchestrator +20 B, harness-roster
# +793..+838 B, roster always-loaded +1,119..+1,395 B, Copilot always-loaded +575 B /
# entry-file +18 B.
# MERGE RE-PIN (main #1157/#1162 into #1158 G4, 2026-11-07): measured with
# `render_into_work_dir(..., profile="compact")` + `measure_artifacts`. Exactly the one failing
# entry: Copilot always-loaded 31,206 -> 31,852 (main +575 B, G4 rules +71 B). Left inside
# the tolerance: rules +71 B, orchestrator +20 B, harness-roster +519..+564 B, roster
# always-loaded +845..+1,192 B; the multi-provider AGENTS.md stays 12,519 B.
# RE-PIN (2026-11-10, #1190 G1 primary gate text + T8/T10/T18 wording): Opencode entry-file 3,807 -> 4,724 B (Opencode is the only provider that derives `primary`).
# RE-PIN (2026-11-19, issue #1247 commit trailer rule line): measured with
# `render_into_work_dir(..., profile="compact")` + `measure_artifacts`, not derived
# arithmetically. The new trailer line in `rules/1-generic/commit-conventions.md`
# is embedded in the six shared AGENTS.md entry files and grows each by 376-441 B
# (the exact delta is provider-dependent after placeholder substitution).
# Exactly the seven failing entries are re-pinned (old Ist -> measured Ist):
#   * Codex/entry-file 3,739 -> 4,174 (+435)
#   * Gemini/entry-file 11,274 -> 11,715 (+441); Gemini/always-loaded is the same
#     artifact (its rules are embedded), 11,274 -> 11,715 (+441).
#   * KimiCode/entry-file 3,749 -> 4,184 (+435)
#   * Mammouth/entry-file 3,747 -> 4,182 (+435)
#   * Opencode/entry-file 4,724 -> 5,100 (+376)
#   * ZCode/entry-file 4,652 -> 5,087 (+435)
# Left inside the existing tolerance on purpose (pins unchanged): Claude/entry-file
# 2,459, Copilot/entry-file 10,915, Continue/full-profile artifacts and every
# orchestrator/rules/harness-roster entry (the trailer rule is not part of them).
# AC-26 targets are unchanged; `compact` stays opt-in/unverified (IC-36).
# RE-PIN (2026-11-20, worker-control-capability 2.3): 13 entries moved (B2 gated prose +
# B4 #1172 merge sentence + worker-control tool wording). Re-measured with
# `render_into_work_dir(profile="compact")` + `measure_artifacts`; only violating entries moved.
# RE-PIN (#1217, 2026-11-23): same approved rule-doc additions as the full
# profile; re-measured with `render_into_work_dir(profile="compact")` +
# `measure_artifacts`. Exactly 5 violating entries moved (old -> measured);
# tolerances and AC-26 targets unchanged.
# RE-PIN (2026-11-30, PR #1399, manager 1.28.1): the same #1341 cleanup step as
# the `full` profile, re-measured with `render_into_work_dir(profile="compact")`
# + `measure_artifacts` (`scripts/measure_context_repin.py --profile compact`).
# `Claude/always-loaded` was the only compact artifact above its tolerance
# (644,868 -> 649,114 vs. ceiling 648,964 = pin + 4,096); the other entries moved
# because the pins were stale from the same merged-main deltas (entry-file +150,
# rules +70). Cut-vs-re-pin see the `_IST_FULL` note: a cut below the old
# ceiling would gut the mandated cleanup step. All values are measured Ist.
#
# RE-PIN (#1461 cycle 2, 2026-12-05, manager 2.0.1 §10b/§10c/§10d correction):
# measured with `scripts/measure_context_repin.py --profile compact`, never
# extrapolated. Same cause as the `full` re-pin above (the corrected manager
# body grows every roster), the violating set is identical in shape:
# `always-loaded` (+5,132 Claude, +4,919 Codex/KimiCode/Mammouth/ZCode, +4,987
# Opencode) and `harness-roster` (+4,911) exceed the 4 KB tolerance; entry-file,
# orchestrator and rules move inside it and are re-pinned so component and
# aggregate pins agree.
#
# RE-PIN (#1176 waiting-handback contract, 2026-12-08, orchestrator 8.12.8,
# spec docs/specs/2026-12-08-orchestrator-handback-waiting-spec.md): measured
# with `scripts/measure_context_repin.py --profile compact`, never
# extrapolated. Same cause as the `full` re-pin above; exactly one entry
# exceeds the tolerance and is re-pinned:
#   * orchestrator: Opencode 33,816 -> 35,761 (+1,945). New ceiling
#     35,761 + 4,096 = 39,857.
# Opencode/always-loaded 630,024 -> 632,194 (+2,170) and harness-roster
# 624,543 -> 626,713 (+2,170) follow but stay inside tolerance (pins unchanged).
# #1379 re-pin (same cause as `_IST_FULL`): compact profile, adopted from
# scripts/measure_context_repin.py --profile compact.
# #1278: the always-on report-contract rule (+740 B) and its lazy-table row
# grow the compact renders exactly like the full ones: +759 B on
# Claude/always-loaded (rules dir), +882 B on Continue and +890 B on Copilot
# (native rules dir plus always-loaded). Re-pinned with
# scripts/measure_context_repin.py --profile compact.
# RE-PIN (#1400 delivery-contract rule, 2026-12-09): same cause as the `full`
# re-pin above, measured with `scripts/measure_context_repin.py --profile
# compact`. The gated rule is not delivered to the default measurement
# projects; the remaining deltas are the orchestrator pointer line and the git
# template edits, re-pinned so component and aggregate pins agree.
# RE-PIN (#1279, same cause as `_IST_FULL`): measured with
# `scripts/measure_context_repin.py --profile compact`, never extrapolated.
# Exactly the nine orchestrator entries exceed their 4 KB tolerance and are
# re-pinned (+1907 B each; Codex +1912 B); the aggregate pins stay unchanged.
# RE-PIN (OMR-01..OMR-15, same cause as `_IST_FULL`): measured with
# `scripts/measure_context_repin.py --profile compact`, never extrapolated. Every
# reported deviation is re-pinned so component and aggregate pins agree; the
# orchestrator pins already matched.
# RE-PIN (#1113, same cause as `_IST_FULL`): Opencode/orchestrator
# 37748 -> 39221 (`scripts/measure_context_repin.py --profile compact`);
# every other reported deviation stays within tolerance.
# RE-PIN (#960 model_range §4 paragraph, same cause as `_IST_FULL`):
# Opencode/orchestrator 39221 -> 40384
# (`scripts/measure_context_repin.py --profile compact`); every other reported
# deviation stays within tolerance.
# RE-PIN (#1211 issue-conventions default flip, same cause as `_IST_FULL`):
# Opencode/always-loaded 636338 -> 640670 and Opencode/harness-roster
# 630945 -> 635254 (`scripts/measure_context_repin.py --profile compact`);
# every other reported deviation stays within tolerance.
# RE-PIN (#957 pr templates, 2026-12-16): same agent-template growth as the
# full profile (manager §7b, meta-feedback labels, git/release rule
# references); measured with `scripts/measure_context_repin.py --profile
# compact`. Only the always-loaded/harness-roster entries exceeding tolerance
# are re-pinned (Claude, Codex, KimiCode, Mammouth, ZCode).
# RE-PIN (delegation-first orchestrator 8.20.0 / explorer 1.6.0, 2026-12-17):
# same cause as the `full` re-pin, measured with
# `scripts/measure_context_repin.py --profile compact`, never extrapolated.
# Complete list of non-zero deltas; only the `EXCEEDS_TOLERANCE` entries are
# re-pinned, the rest stays inside tolerance on purpose:
#   * orchestrator (all nine re-pinned): Claude 35,959 -> 38,310 (+2,351),
#     Codex 35,797 -> 37,753 (+1,956), Continue 37,982 -> 39,946 (+1,964),
#     Copilot 37,851 -> 39,813 (+1,962), Gemini 39,091 -> 41,435 (+2,344),
#     KimiCode 36,469 -> 38,434 (+1,965), Mammouth 34,881 -> 36,863 (+1,982),
#     Opencode 40,384 -> 42,030 (+1,646), ZCode 35,104 -> 37,065 (+1,961).
#   * Opencode always-loaded 640,670 -> 646,337 (+5,667), harness-roster
#     635,254 -> 640,921 (+5,667) — both re-pinned; include the same inherited
#     unpinned #957 roster drift as the full profile.
#   * harness-roster (pins unchanged): Claude 638,058 -> 640,496 (+2,438),
#     Codex 631,532 -> 633,969 (+2,437), KimiCode 638,826 -> 641,267 (+2,441),
#     Mammouth 634,058 -> 636,498 (+2,440), ZCode 635,792 -> 638,229 (+2,437).
#   * always-loaded (pins unchanged): Claude 666,919 -> 669,357 (+2,438),
#     Codex 636,022 -> 638,459 (+2,437), KimiCode 643,326 -> 645,767 (+2,441),
#     Mammouth 638,556 -> 640,996 (+2,440), ZCode 641,195 -> 643,632 (+2,437).
#   * pre-existing stale pins (NOT caused by delegation-first; unchanged
#     rules/ and role descriptions): rules Claude 26,094 -> 26,338 (+244),
#     Continue 29,955 -> 29,711 (-244), Copilot 29,674 -> 29,430 (-244);
#     Continue/always-loaded 30,398 -> 30,154 (-244), Copilot/always-loaded
#     39,937 -> 40,317 (+380); compact entry-file +23 on the six AGENTS.md
#     providers (Codex 4,467 -> 4,490, Gemini 12,008 -> 12,031, KimiCode 4,477
#     -> 4,500, Mammouth 4,475 -> 4,498, Opencode 5,393 -> 5,416, ZCode 5,380
#     -> 5,403); Gemini/always-loaded matches its entry-file (+23). All inside
#     tolerance.
# RE-PIN (#1004 Phase 1 planner plan contract, same cause as the `full` re-pin
# above): measured with `scripts/measure_context_repin.py --profile compact`,
# never extrapolated. The same `EXCEEDS_TOLERANCE` set is re-pinned (the
# planner growth plus the documented inherited #957 roster drift):
# always-loaded Claude 666,919 -> 671,634 (+4,715), Codex 636,022 -> 640,705
# (+4,683), KimiCode 643,326 -> 648,013 (+4,687), Mammouth 638,556 -> 643,242
# (+4,686), ZCode 641,195 -> 645,878 (+4,683); harness-roster Claude 638,058 ->
# 642,742 (+4,684), Codex 631,532 -> 636,215 (+4,683), KimiCode 638,826 ->
# 643,513 (+4,687), Mammouth 634,058 -> 638,744 (+4,686), ZCode 635,792 ->
# 640,475 (+4,683). Opencode stays inside tolerance (always-loaded 646,337 ->
# 648,583, harness-roster 640,921 -> 643,167, +2,246 each); the compact
# entry-file +23 deltas and rules Claude 26,094 -> 26,369 stay inside
# tolerance.
# RE-PIN (#1523 P0a, new role `plugin-lifecycle-manager`, 2026-12-21; same cause
# as the `full` re-pin above): measured with
# `scripts/measure_context_repin.py --profile compact`, never extrapolated. Only
# the `EXCEEDS_TOLERANCE` entries are re-pinned:
#   * always-loaded: Claude 671,634 -> 676,781 (+5,147), Codex 640,705 ->
#     645,815 (+5,110), KimiCode 648,013 -> 653,196 (+5,183), Mammouth 643,242
#     -> 648,401 (+5,159), Opencode 646,337 -> 653,731 (+7,394), ZCode 645,878
#     -> 651,020 (+5,142).
#   * harness-roster: Claude 642,742 -> 647,889 (+5,147), Codex 636,215 ->
#     641,325 (+5,110), KimiCode 643,513 -> 648,696 (+5,183), Mammouth 638,744
#     -> 643,903 (+5,159), Opencode 640,921 -> 648,315 (+7,394), ZCode 640,475
#     -> 645,617 (+5,142).
#   * the per-provider compact entry-file +23 deltas (Codex/KimiCode/Mammouth/
#     Opencode/ZCode) and Gemini's +111 (shared AGENTS.md) stay inside tolerance.
# MERGE RE-PIN (#1670 re-merge, 2026-12-21; same cause as the `full` block
# above): measured with `scripts/measure_context_repin.py --profile compact`.
# Only the `EXCEEDS_TOLERANCE` entries are re-pinned:
#   * always-loaded: KimiCode 648,013 -> 655,552 (+7,539), Mammouth 643,242 ->
#     650,750 (+7,508), Opencode 651,119 -> 656,355 (+5,236), ZCode 645,878 ->
#     653,376 (+7,498).
#   * harness-roster: KimiCode 643,513 -> 651,052, Mammouth 638,744 -> 646,252,
#     Opencode 645,703 -> 650,939, ZCode 640,475 -> 647,973.
#   * inside tolerance, pins unchanged: Claude 676,781 -> 679,137 (+2,356),
#     Codex 645,815 -> 648,164 (+2,349), the orchestrator rows (+1..+275), the
#     per-provider entry-file +23 deltas and Gemini's +111 (shared AGENTS.md).
# RE-PIN (combined 7-issue tree: #1713 #1707 #1700 #1681 #1685 #1683 #1675,
# 2026-12-22): measured fresh with `scripts/measure_context_repin.py --profile
# compact`, never extrapolated. Same cause as the `full` re-pin above. Only the
# `EXCEEDS_TOLERANCE` entries are re-pinned:
#   * rules: Claude 26,094 -> 26,867 (+773).
#   * harness-roster: Claude 647,889 -> 652,853 (+4,964), Codex 641,325 ->
#     646,282 (+4,957).
#   * always-loaded: Claude 676,781 -> 682,280 (+5,499), Codex 645,815 ->
#     651,307 (+5,492), Continue 30,398 -> 31,043 (+645), Copilot 39,937 ->
#     41,000 (+1,063), Gemini 12,008 -> 12,654 (+646).
#   * entry-file: Codex 4,467 -> 5,025, Gemini 12,008 -> 12,654, KimiCode
#     4,477 -> 5,035, Mammouth 4,475 -> 5,033, Opencode 5,393 -> 5,951, ZCode
#     5,380 -> 5,938.
#   * inside tolerance, pins unchanged: KimiCode/Mammouth/Opencode/ZCode
#     always-loaded +3,141..+3,149 and harness-roster +2,606..+2,614, Continue/
#     Copilot rules (+465/+285), Claude entry-file +37, orchestrator deltas
#     (+1..+275).
# RE-PIN (model library, agent-meta-manager 2.3.0 section 8d, 2026-12-23):
# measured fresh with `scripts/measure_context_repin.py --profile compact`. Only
# the `EXCEEDS_TOLERANCE` entries are re-pinned; the rest stays in tolerance.
#   * KimiCode: always-loaded 655,552 -> 661,177, harness-roster 651,052 -> 656,700.
#   * Mammouth: always-loaded 650,750 -> 655,351, harness-roster 646,252 -> 650,876.
#   * Opencode: always-loaded 656,355 -> 660,984, harness-roster 650,939 -> 655,563.
#   * ZCode: always-loaded 653,376 -> 658,993, harness-roster 647,973 -> 653,613.
# RE-PIN (release defaults, release 1.15.0 + default `advisory` checklist, 2026-12-23):
# measured fresh with `scripts/measure_context_repin.py --profile compact`. The
# release agent grows by ~6.6 KB per provider; only the `EXCEEDS_TOLERANCE`
# entries are re-pinned.
#   * Claude: always-loaded 682,280 -> 691,225, harness-roster 652,853 -> 662,456.
#   * Codex: always-loaded 651,307 -> 660,212, harness-roster 646,282 -> 655,745.
#   * KimiCode: always-loaded 661,177 -> 667,746, harness-roster 656,700 -> 663,269.
#   * Mammouth: always-loaded 655,351 -> 661,920, harness-roster 650,876 -> 657,445.
#   * Opencode: always-loaded 660,984 -> 667,553, harness-roster 655,563 -> 662,132.
#   * ZCode: always-loaded 658,993 -> 665,562, harness-roster 653,613 -> 660,182.
# RE-PIN (local model routing D9/D10/D11, same cause as the `full` re-pin):
# measured fresh with `scripts/measure_context_repin.py --profile compact`.
# Only the `EXCEEDS_TOLERANCE` entries are re-pinned; the rest stays inside
# tolerance.
#   * orchestrator (all nine re-pinned): Claude 38,310 -> 58,052, Codex
#     37,753 -> 57,489, Continue 39,946 -> 59,865, Copilot 39,813 -> 59,757,
#     Gemini 41,435 -> 61,144, Hermes 40,146 -> 60,065, KimiCode 38,434 ->
#     58,203, Mammouth 36,863 -> 56,591, Opencode 42,030 -> 62,032, ZCode
#     37,065 -> 56,807.
#   * always-loaded + harness-roster (Claude, Codex, KimiCode, Mammouth,
#     Opencode, ZCode):
#     always-loaded Claude 691,225 -> 711,099, Codex 660,212 -> 680,086,
#     KimiCode 667,746 -> 687,620, Mammouth 661,920 -> 681,794, Opencode
#     667,553 -> 687,427, ZCode 665,562 -> 685,436; harness-roster Claude
#     662,456 -> 682,331, Codex 655,745 -> 675,620, KimiCode 663,269 ->
#     683,144, Mammouth 657,445 -> 677,320, Opencode 662,132 -> 682,007,
#     ZCode 660,182 -> 680,057.
# RE-PIN (#1767, native ask-user default, 2026-12-30):
# measured fresh with `scripts/measure_context_repin.py --profile compact`;
# only over-tolerance pins are re-pinned (Claude/rules,
# Continue/always-loaded+rules, Copilot/always-loaded+rules).
_IST_COMPACT: Dict[str, Dict[str, int]] = {
    "Claude": {"always-loaded": 711099, "entry-file": 2523, "harness-roster": 682331, "orchestrator": 61607, "rules": 28417},
    "Codex": {"always-loaded": 680086, "entry-file": 5025, "harness-roster": 675620, "orchestrator": 60402},
    "Continue": {"always-loaded": 32038, "entry-file": 443, "orchestrator": 62773, "rules": 31595},
    "Copilot": {"always-loaded": 42303, "entry-file": 10887, "orchestrator": 62665, "rules": 31322},
    "Gemini": {"always-loaded": 12654, "entry-file": 12654, "orchestrator": 64052},
    # RE-PIN (Batch 6, #1701/#1702): Hermes now renders AGENTS.md + skills.
    # Measured with the fixture's own compact seam, never extrapolated.
    "Hermes": {"always-loaded": 11748, "entry-file": 11748, "orchestrator": 63004},
    "KimiCode": {"always-loaded": 687620, "entry-file": 5035, "harness-roster": 683144, "orchestrator": 61111},
    "Mammouth": {"always-loaded": 681794, "entry-file": 5033, "harness-roster": 677320, "orchestrator": 59499},
    "Opencode": {"always-loaded": 687427, "entry-file": 5951, "harness-roster": 682007, "orchestrator": 63613},
    "ZCode": {"always-loaded": 685436, "entry-file": 5938, "harness-roster": 680057, "orchestrator": 59715},
}

COMPACT_BUDGET_CEILINGS: Dict[str, Dict[str, int]] = {
    provider: {artifact: _ceiling(size) for artifact, size in artifacts.items()}
    for provider, artifacts in _IST_COMPACT.items()
}

# The AGENTS.md providers share one context file; measured in a single project
# with all of them active (`compact`). Derived from the registry by the declared
# ``context_file`` (issue #1240): a provider that moves to AGENTS.md joins the
# shared-file measurement automatically, no list to maintain here.
_AGENTS_MD_CONTEXT_PROVIDERS = tuple(
    provider
    for provider in ALL_PROVIDERS
    if (load_providers_config(REPO_ROOT, {}).get(provider) or {}).get("context_file") == "AGENTS.md"
)
# MERGE RE-PIN (2026-10-26): measured 12,193 B on the merged tree; the branch value
# already carried #1015 + fix A, and #1013's evidence gates are role-body text that
# does not enter this shared entry file. Main's 11,257 B predates the #1015 roles.
# MERGE RE-PIN (main #1151 G1 into #1157, 2026-11-07): measured 12,519 B (+326 = the
# #1157 a2a gate-3 sentence +76 and the G1 `use-orchestrator` strict/worker-git sentences +250).
# RE-PIN (2026-11-19, issue #1247): measured 12,960 B (+441) with the shared
# `render_into_work_dir(..., profile="compact")` seam; the embedded trailer rule line
# grows the shared AGENTS.md. The single-provider compact entry-file pins above
# follow the same cause. The 32,768 B hard cap is untouched and still holds.
# RE-PIN (combined 7-issue tree: #1713 #1707 #1700 #1681 #1685 #1683 #1675,
# 2026-12-22): re-measured with the shared compact seam, not extrapolated:
# 13,183 -> 13,899 B (+716), above the previous ceiling (13,446). Same rule-text
# growth as the compact entry-file pins above.
_IST_COMPACT_MULTI_AGENTS_MD = 13899

# AC-26 size targets for `compact`, as DATA (never a library constant; C7).
# ESTIMATES (Spec section 11): goals, not measurements. `compact` ships
# opt-in/unverified (IC-36) and AC-24/AC-25 are unfulfilled, so these are
# recorded and checkable but not asserted as met. AC-26 forbids a silent
# adjustment -- a changed value needs a spec revision.
# storage: "pin"        = test-only data (this table);
#          "capability" = already a config key (C7,
#                         config/provider-capabilities.yaml), surfaced by the
#                         report as the artifact's `cap`/`cap_kind`.
COMPACT_BUDGET_TARGETS: Tuple[Tuple[str, int, str, str], ...] = (
    ("Claude orchestrator <= 32 KB", 32 * 1024, "bytes", "pin"),
    ("AGENTS.md single provider <= 8 KB", 8 * 1024, "bytes", "pin"),
    ("AGENTS.md multi provider <= 12 KB", 12 * 1024, "bytes", "pin"),
    ("AGENTS.md multi provider < 32,768 B", 32768, "bytes", "capability"),
    ("Gemini AGENTS.md <= 9 KB", 9 * 1024, "bytes", "pin"),
    ("Continue always-on rules <= 2 KB", 2 * 1024, "bytes", "pin"),
    ("Copilot instruction file <= 4,000 chars", 4000, "chars", "capability"),
)
COMPACT_TARGET_ESTIMATE_LABEL = "ESTIMATE (Spec section 11 / AC-26)"


def measured_in_unit(stat: Mapping[str, int], unit: str) -> int:
    """Return *stat*'s size in *unit*.

    Supported units are ``"bytes"`` (``stat["bytes"]``) and ``"chars"``
    (``stat["chars"]``, the decoded character count); any other unit raises, so a
    byte metric is never silently compared against a target in a different unit.
    """
    if unit == "bytes":
        return stat["bytes"]
    if unit == "chars":
        return stat["chars"]
    raise ValueError(f"unsupported target unit: {unit!r}")


def check_target(stat: Mapping[str, int], target: Tuple[str, int, str, str]) -> str:
    """Return a violation message when *stat* exceeds *target* in the target's unit.

    The comparison uses the unit the target declares (``bytes``/``chars``); the
    stat must carry that metric (see :func:`measured_in_unit`). Targets are
    estimates, so the caller decides whether to assert. Used to prove a grown
    artifact trips the target check (künstliche Vergrößerung ⇒ rot).
    """
    name, limit, unit, _storage = target
    value = measured_in_unit(stat, unit)
    return f"{name}: {value} {unit} > {limit}" if value > limit else ""


def _matrix_config(root: Path, name: str, providers: Sequence[str]) -> Path:
    config = root / name / ".meta-config" / "project.yaml"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(
        'agent-meta-version: "2.0.0-beta.1"\n'
        "ai-providers:\n" + "".join(f"- {p}\n" for p in providers) +
        "dod-preset: rapid-prototyping\n"
        "variables:\n  PROJECT_NAME: matrix\n  PROJECT_PREFIX: mx\n",
        encoding="utf-8")
    return config


def _matrix_mappings() -> dict:
    return cr.merge_provider_mappings(
        load_providers_config(REPO_ROOT, {}), load_provider_capabilities(REPO_ROOT))


@pytest.fixture(scope="module")
def measured_compact(tmp_path_factory):
    root = tmp_path_factory.mktemp("budgets-compact")
    mappings = _matrix_mappings()
    report: dict = {}
    works: dict = {}
    for provider in ALL_PROVIDERS:
        config = _matrix_config(root, provider, [provider])
        work = root / (provider + "-work")
        paths = resolve_tmp_paths(root / provider, {})
        cr.render_into_work_dir(REPO_ROOT, config, work, profile="compact", paths=paths)
        works[provider] = work
        report.update(cr.measure_artifacts(work, [provider], mappings))
    return report, mappings, works


@pytest.fixture(scope="module")
def measured_compact_multi(tmp_path_factory):
    root = tmp_path_factory.mktemp("budgets-compact-multi")
    mappings = _matrix_mappings()
    config = _matrix_config(root, "multi", _AGENTS_MD_CONTEXT_PROVIDERS)
    work = root / "work"
    paths = resolve_tmp_paths(root / "multi", {})
    cr.render_into_work_dir(REPO_ROOT, config, work, profile="compact", paths=paths)
    return cr.measure_artifacts(work, _AGENTS_MD_CONTEXT_PROVIDERS, mappings)


def test_compact_profile_within_ceilings(measured_compact):
    report, _mappings, _works = measured_compact
    assert check_ceilings(report, COMPACT_BUDGET_CEILINGS) == []


def test_compact_inflated_artifact_exceeds_ceiling(measured_compact):
    """Meta-test: really growing a compact render makes the check fail."""
    _report, mappings, works = measured_compact
    provider = ALL_PROVIDERS[0]
    caps = mappings[provider]
    target = works[provider] / caps["agents_dir"] / (
        "orchestrator" + (caps.get("agent_ext") or ".md"))
    original = target.read_bytes()
    limit = COMPACT_BUDGET_CEILINGS[provider]["orchestrator"]
    try:
        target.write_bytes(original + b"x" * (limit - len(original) + 1))
        violations = check_ceilings(
            cr.measure_artifacts(works[provider], [provider], mappings), COMPACT_BUDGET_CEILINGS)
    finally:
        target.write_bytes(original)
    assert any(v.startswith(f"{provider}/orchestrator:") for v in violations), violations
    assert check_ceilings(
        cr.measure_artifacts(works[provider], [provider], mappings), COMPACT_BUDGET_CEILINGS) == []


def test_compact_targets_are_labelled_estimates():
    """AC-26 targets are recorded as ESTIMATE data, never as a library constant."""
    module = (REPO_ROOT / "scripts" / "lib" / "context_report.py").read_text(encoding="utf-8")
    assert "COMPACT_BUDGET_TARGETS" not in module
    assert all(row[3] in ("pin", "capability") for row in COMPACT_BUDGET_TARGETS)
    assert "ESTIMATE" in COMPACT_TARGET_ESTIMATE_LABEL.upper()


def test_compact_target_check_flags_grown_artifact(measured_compact):
    """A value above its byte target trips the check; the exact target does not."""
    report, _mappings, _works = measured_compact
    provider = ALL_PROVIDERS[0]
    stat = report[provider]["orchestrator"]
    tight = (f"{provider} orchestrator", stat["bytes"] - 1, "bytes", "pin")
    exact = (f"{provider} orchestrator", stat["bytes"], "bytes", "pin")
    assert check_target(stat, tight) != ""
    assert check_target(stat, exact) == ""


def test_compact_target_check_uses_declared_unit():
    """A byte limit and a char limit are evaluated in their own unit."""
    stat = {"bytes": 12, "chars": 8}
    assert check_target(stat, ("bytes t", 10, "bytes", "pin")) != ""
    assert check_target(stat, ("chars t", 10, "chars", "pin")) == ""
    with pytest.raises(ValueError):
        measured_in_unit(stat, "lines")


def test_compact_copilot_target_is_evaluated_in_chars(measured_compact):
    """The 4,000-char Copilot target is checked against the char metric (C7)."""
    report, mappings, works = measured_compact
    caps = mappings["Copilot"]
    stat = dict(report["Copilot"]["entry-file"])
    stat["chars"] = len((works["Copilot"] / caps["context_file"]).read_text(encoding="utf-8"))
    char_target = next(row for row in COMPACT_BUDGET_TARGETS if row[2] == "chars")
    assert char_target[1] == caps["context_soft_cap_chars"] == 4000
    message = check_target(stat, char_target)
    assert message.endswith(" chars > 4000") and str(stat["chars"]) in message


def test_compact_copilot_and_hard_bound_live_as_config_keys(measured_compact):
    """C7: two AC-26 targets are capability config keys, surfaced by the report."""
    caps = load_provider_capabilities(REPO_ROOT)
    assert caps["Copilot"]["context_soft_cap_chars"] == 4000
    assert caps["Codex"]["context_hard_cap_bytes"] == 32768
    report, _mappings, _works = measured_compact
    copilot = report["Copilot"]["entry-file"]
    assert copilot["cap"] == 4000 and copilot["cap_kind"] == "soft-chars"


def test_compact_multi_provider_entry_file_below_hard_cap(measured_compact_multi):
    entry = measured_compact_multi["Codex"]["entry-file"]
    assert entry["cap"] == 32768 and entry["cap_kind"] == "hard-bytes"
    assert entry["bytes"] < 32768
    assert entry["bytes"] <= _ceiling(_IST_COMPACT_MULTI_AGENTS_MD)
    # all AGENTS.md providers read the same shared file
    shared = {
        measured_compact_multi[p]["entry-file"]["bytes"] for p in _AGENTS_MD_CONTEXT_PROVIDERS
    }
    assert shared == {entry["bytes"]}


# ---------------------------------------------------------------------------
# #1514: near-hard-cap guard. The always-on entry block sits close to Codex'
# 32 KiB `project_doc_max_bytes` hard cap, which truncates silently -- three
# rules had to be gated in one week. Decision 2026-12-09: guard first (option
# 3). Slimming (option 2) and lazy-by-default (option 1) are deferred; #1514
# stays open. The guard warns from NEAR_HARD_CAP_RATIO (90 %) of the cap and
# never replaces the hard-cap abort in scripts/lib/context.py.
# ---------------------------------------------------------------------------

#: Measured size of the rendered Codex entry file (AGENTS.md), 2026-12-13:
#: 32,094 B of the 32,768 B hard cap = 97.9 %, 674 B headroom. NOT a budget pin
#: (FULL_BUDGET_CEILINGS stays the profile guard): it only seeds the explicit
#: acknowledgement table below, so growth is a decision instead of a silent re-pin.
#: The a2a `payload.model_override` section (OMR-12) added 688 B. The explanatory
#: singleton bullet in a2a `## Bekannte Grenzen` was then condensed by 751 B
#: (1,349 -> 598 B) to stay below the 32,768 B hard cap. The always-on
#: `agent-memory-boundary` rule is delivered through the file channel
#: (embed: false, fixed lazy pointer) because its body does not fit; the
#: pointer text was shortened at the same time (+162 B net). #1514 stays open;
#: this acknowledgement remains a deliberate decision pin, not a budget target.
#: 2026-12-13 (RFC #548 follow-ups): the plan-scope-lock section is lazy here;
#: the cross-harness clarification plus reclaimed redundant prose in
#: no-worktree-isolation net -54 B (32,094 -> 32,040 B, 728 B headroom).
#: Deliberate, not a silent re-pin.
#: 2026-12-22 (combined 7-issue tree: #1713 #1707 #1700 #1681 #1685 #1683 #1675):
#: re-measured on the working tree, 32,606 B of 32,768 B = 99.5 %, 162 B
#: headroom (near_cap_violations in the `full` matrix). The pin follows the
#: measured Ist, not extrapolated; #1514 stays open.
#: 2026-12-23 (#1713 post-merge hard-cap repair): the Direct-Dispatch block and
#: the routing prose in use-orchestrator plus the no-worktree-isolation body
#: were condensed, so the shared Codex/Gemini render (incl. the compact Gemini
#: bootstrap fallback) fits the 32,768 B cap with margin. Re-measured Codex
#: entry file: 31,893 B of 32,768 B = 97.3 %, 875 B headroom.
#: 2026-12-30 (#1674 refused-commit fallback + hard-cap repair): the
#: use-orchestrator Git Delegation/condensed prose is shortened so the shared
#: Codex/Gemini render stays below the 32,768 B cap; re-measured Codex entry
#: file 32,065 B of 32,768 B = 97.9 %, 703 B headroom; the ack follows the
#: measured Ist so the near-cap guard stays load-bearing.
# Re-measured 2026-12-30 for #1767 (native ask-user default): the Codex entry
# file is 32,481 B (was 32,065 B when #1514 first acknowledged it); the same
# 32 B render slack below stays in place.
# Re-measured 2026-12-31 (#1767 hard-cap repair): condensed shared rule prose
# lowers the Codex entry file to 31,581 B (well below the 32,768 B hard cap);
# the 32 B render slack stays in place.
NEAR_CAP_CODEX_ENTRY_BYTES = 31581
#: Jitter allowance for the render (scratch root path + date stamp). Measured
#: drift between two --basetemp roots of different lengths
#: (/var/tmp/pytest-1514g vs /var/tmp/pytest-1514g-longer-basetemp-name): 0 B --
#: the Codex entry file does not embed the scratch path. 32 B covers a
#: date-stamp length change and stays far below the 875 B headroom.
NEAR_CAP_RENDER_SLACK = 32

#: Providers allowed to sit in the near-hard-cap band. Deliberately test-only:
#: the guard itself is provider-agnostic (keyed on the `hard-bytes` capability).
#: A new entry, or a raised `max_bytes`, is a decision -- name the issue and the
#: reason instead of silently re-pinning.
NEAR_HARD_CAP_ACKNOWLEDGED: Dict[str, Dict[str, object]] = {
    "Codex": {
        "max_bytes": NEAR_CAP_CODEX_ENTRY_BYTES + NEAR_CAP_RENDER_SLACK,
        "issue": "#1514",
        "reason": "32 KiB project_doc_max_bytes hard cap; always-on block at ~97.3 %",
    },
}


def near_cap_violations(report: Mapping[str, Mapping]) -> List[str]:
    """Violations of the near-hard-cap acknowledgement table (#1514).

    * (i) a hard-capped provider at/above ``NEAR_HARD_CAP_RATIO`` without an ack,
    * (ii) an acknowledged provider above its acknowledged ``max_bytes``,
    * (iii) a stale ack for a provider below the ratio -- or one that disappeared
      from the report / lost its hard cap (the ack must be removed, not silently
      skipped).

    The ack is resolved before the report entry is filtered, so a vanishing or
    de-hard-capped provider still reports as stale.
    """
    violations = []
    for provider in sorted(set(report) | set(NEAR_HARD_CAP_ACKNOWLEDGED)):
        ack = NEAR_HARD_CAP_ACKNOWLEDGED.get(provider)
        entry = ((report.get(provider) or {}).get("entry-file")) or {}
        cap = entry.get("cap")
        used = entry.get("bytes")
        hard_capped = (
            entry.get("cap_kind") == "hard-bytes"
            and isinstance(cap, int) and not isinstance(cap, bool)
            and isinstance(used, int) and not isinstance(used, bool)
        )
        if not hard_capped or used < cb.NEAR_HARD_CAP_RATIO * cap:
            if ack is not None:
                violations.append(
                    f"{provider}: stale acknowledgement ({ack['issue']}) -- entry file "
                    "is below the near-cap ratio, skipped or no longer hard-capped; "
                    "remove it")
            continue
        if ack is None:
            violations.append(
                f"{provider}: {used}/{cap} bytes near the hard cap without an "
                "acknowledgement -- measure it, then ack it in "
                "NEAR_HARD_CAP_ACKNOWLEDGED (#1514)")
        elif used > int(ack["max_bytes"]):
            violations.append(
                f"{provider}: {used} bytes exceed the acknowledged "
                f"{ack['max_bytes']} bytes ({ack['issue']}) -- gate a rule or "
                "raise the ack deliberately")
    return violations


def test_ac07_near_cap_violations_branches():
    """All three ack-table branches on fabricated reports (deterministic, no render)."""
    codex_limit = int(NEAR_HARD_CAP_ACKNOWLEDGED["Codex"]["max_bytes"])

    def entry(used, cap=1000, kind="hard-bytes"):
        return {"entry-file": {"bytes": used, "cap": cap, "cap_kind": kind}}

    # (i) unacknowledged provider in the near band; the acked Codex is neutral
    violations = near_cap_violations({"Alpha": entry(900), "Codex": entry(codex_limit, 32768)})
    assert len(violations) == 1 and violations[0].startswith("Alpha:"), violations
    # (ii) acknowledged provider above its max_bytes
    violations = near_cap_violations({"Codex": entry(codex_limit + 1, 32768)})
    assert len(violations) == 1 and "exceed the acknowledged" in violations[0], violations
    # (iii) stale ack: below the ratio, gone from the report, or no longer hard-capped
    for report in ({"Codex": entry(899)},
                   {},
                   {"Codex": entry(900, kind="soft-bytes")},
                   {"Codex": {"entry-file": {"cap": 32768, "cap_kind": "hard-bytes"}}}):
        violations = near_cap_violations(report)
        assert len(violations) == 1 and "stale acknowledgement" in violations[0], (report, violations)


def test_ac07_entry_file_near_hard_cap_guard(measured):
    """#1514 AC-2: the near-cap guard is load-bearing on the real Codex entry file."""
    projects, mappings = measured
    report = _measure(projects, mappings)
    entry = report["Codex"]["entry-file"]
    cap = entry["cap"]
    pct = 100.0 * entry["bytes"] / cap
    headroom = cap - entry["bytes"]
    assert entry["cap_kind"] == "hard-bytes"
    assert entry["bytes"] >= cb.NEAR_HARD_CAP_RATIO * cap, (
        f"Codex entry file: {entry['bytes']} B = {pct:.1f} % of the {cap} B hard "
        f"cap, {headroom} B headroom -- below the {cb.NEAR_HARD_CAP_RATIO:.0%} "
        "guard, so the guard would not be load-bearing")
    (finding,) = cb.check_near_hard_cap(
        projects["Codex"], ["Codex"], mappings, None, report=report)
    assert finding.check == "context.near-hard-cap"
    assert finding.severity is Severity.WARNING
    for expected in ("Codex", str(entry["bytes"]), str(cap), f"{pct:.1f}%",
                     f"{headroom} bytes headroom"):
        assert expected in finding.message, (expected, finding.message)
    assert "#1514" in finding.suggestion


def _entry_report(provider: str, used: int, cap: int | None = 1000,
                  cap_kind: str = "hard-bytes") -> dict:
    return {provider: {"entry-file": {
        "bytes": used, "lines": 1, "tokens_est": 1, "cap": cap, "cap_kind": cap_kind}}}


def test_ac07_near_hard_cap_boundary():
    """Inclusive at exactly 90 %, silent one byte below, no duplicate at the cap."""
    caps = {"P": {"context_file": "ENTRY.md"}}

    def findings(used: int, **kwargs) -> list:
        return cb.check_near_hard_cap(
            REPO_ROOT, ["P"], caps, None, report=_entry_report("P", used, **kwargs))

    threshold = int(cb.NEAR_HARD_CAP_RATIO * 1000)  # cap 1000 -> exactly 900
    assert cb.NEAR_HARD_CAP_RATIO == 0.90 and threshold == 900
    assert [f.check for f in findings(threshold)] == ["context.near-hard-cap"]
    assert findings(threshold - 1) == []
    assert findings(1000) == []  # at the cap: context.over-hard-cap's job
    assert findings(900, cap_kind="soft-bytes") == []  # only hard caps
    assert findings(900, cap=None) == []  # no cap declared
    # providers reading the same file are named in the finding
    shared_caps = {"P": {"context_file": "ENTRY.md"}, "Q": {"context_file": "ENTRY.md"}}
    shared_report = {**_entry_report("P", 900), "Q": {"entry-file": {
        "bytes": 120, "lines": 1, "tokens_est": 1, "cap": 1000, "cap_kind": "hard-bytes"}}}
    (finding,) = cb.check_near_hard_cap(
        REPO_ROOT, ["P", "Q"], shared_caps, None, report=shared_report)
    assert "shared with: Q" in finding.message


def test_ac07_near_hard_cap_new_rule_is_caught(measured):
    """A few appended bytes on the always-on entry file trip the ack table."""
    projects, mappings = measured
    target = projects["Codex"] / mappings["Codex"]["context_file"]
    original = target.read_bytes()
    assert near_cap_violations(_measure(projects, mappings)) == []
    try:
        target.write_bytes(original + b"x" * 64)
        violations = near_cap_violations(_measure(projects, mappings))
    finally:
        target.write_bytes(original)
    assert any(v.startswith("Codex:") for v in violations), violations
    assert near_cap_violations(_measure(projects, mappings)) == []


# ---------------------------------------------------------------------------
# Routing line budget (IC-10 / AC-28)
# ---------------------------------------------------------------------------

def test_routing_budget_names_the_five_longest_lines():
    from lib.intent_routing import routing_budget_warning

    lines = [f"role-{n}|req|{'x' * (130 + n)}|" for n in range(8)]
    block = "\n".join(lines + ["pipeline:p|" + "y" * 900]) + "\n"
    warning = routing_budget_warning(block)
    assert warning.startswith("routing.budget: ")
    assert [f"role-{n}" in warning for n in range(8)] == [False] * 3 + [True] * 5
    assert routing_budget_warning("role-a|req|" + "x" * 128 + "|\n") is None   # exactly 140 bytes
    assert routing_budget_warning("") is None


def test_routing_budget_framework_lines_stay_within_the_mean():
    """AC-28: in this repo an exceeded mean is a test failure."""
    from lib.agents import render_routing_lines
    from lib.delegation_table import get_routing_rules
    from lib.intent_routing import routing_budget_warning
    from lib.routing_manifest import framework_routing_model

    rules = get_routing_rules(REPO_ROOT, {}, {}, model=framework_routing_model(REPO_ROOT))["rules"]
    assert routing_budget_warning(render_routing_lines(rules, [], [])) is None
