---
plan-id: planner-parallel-plan-contract
pipeline_stages:
  implement: 1
---
# Planner-Parallelitäts- und Plan-Vertrag (#1004) Implementation Plan

> Status: APPROVED (2026-12-20, user decision) — Gate 1 geschlossen
> Rev.: 3 · Datum: 2026-12-21 · Basis `97d5794d` · Rev. 2: Review-Findings F2–F6/F8 eingearbeitet (Deviations, Task-6-Scope für AC-6/AC-7, Testzahlen), Status `APPROVED` · Rev. 3: Umsetzungsstand Phase 3 (Tasks 7–12) mit den Deviations D7–D9 (Nutzerentscheidung A `read_only_bash`), Dateilisten nachgezogen
> **Freigabe:** Der User hat #1004 am 2026-12-20 freigegeben (Gate 1 geschlossen). Tasks sind startbar; Gate 2 (O1–O6) ist mit derselben Freigabe entschieden (Rev. 2).
> **Umsetzungsstand (Rev. 3, 2026-12-21):** Tasks 1–12 umgesetzt, alle 55 Steps im Ledger abgehakt; der Commit-/PR-Schritt (5 Phasen-PRs) ist als Follow-up offen. Evidenz: `.tmp/logs/1004-phase3-*.log`.
> **Trace-Anker:** `spec-id: SPEC-planner-parallel-plan-contract`
> Klasse: **L / Bounded mit Review-Loop** — 12 Tasks, 5 Phasen/PRs, 5 Wellen, max. 4 parallel
> **Format-Vorbild:** `docs/plans/2026-12-16-delegation-first-orchestrator-plan.md`

**Spec:** docs/specs/2026-12-20-planner-parallel-plan-contract-spec.md

**Goal:** #1004 in sechs Teilen umsetzen — der Plan wird zum mechanisch prüfbaren Vertrag: Parallelität über `Depends on`/`Parallel with`/`Conflicts with` mit Gruppen-Validierung gegen `max-parallel-agents`, Phasen als PR-Grenzen, Review-Befunde als `RVW`-IDs im Task, Live-Verifikation als Pflichtfeld, Handback + Resume über den bestehenden read-only Rehydrate-Pfad, und der `planner` erhält eine eng gefasste read-only Bash-Allowlist.

**Architecture:** Die Arbeit ist eine Vertrags-Einführung ohne neue Engine. Der `planner`-Template-Vertrag (`agents/1-generic/planner.md`, `rules/1-generic/writing-plans.md`) wird um zehn Pflichtfelder und drei Pflichtabschnitte (Mermaid-Matrix, Phasen-/PR-Tabelle, Live-Verifikation) erweitert. Der Validator lernt die Felder lesen (`scripts/lib/consistency/spec_plan.py`: Feldgrenzen, Task-Vertrag, Review-Findings) und die Gruppen prüfen (`scripts/lib/orchestration.py::parallel_groups_from_tasks` + `validate_parallel_matrix`). Der Ledger-Writer (`scripts/lib/plan_ledger.py`) erhält Review-Findings-Blöcke beim Checkbox-Rewrite. Der Orchestrator bekommt einen Resume-Verweis auf `sync.py --rehydrate` ohne Änderung am `HANDOFF_STATE`-Contract aus #1176. Der Planner bekommt `Bash` plus exakte argv-Allowlist nach dem Muster von `meta-doctor`.

**Tech Stack:** Python 3 (stdlib), PyYAML (dokumentierte Runtime-Ausnahme), pytest, `scripts/sync.py` (`--validate`, `--dry-run`, `--rehydrate`, `--update-plan-ledger`), `scripts/consistency-check.py`, `scripts/doc-index-check.py`, `scripts/check_plan_scope.py`, `scripts/check_plan_refs.py`, Markdown/YAML/JSON.

## Ausführungs-Gate

- **Gate 1 — Spec + Plan `APPROVED`: GESCHLOSSEN (2026-12-20, User-Entscheidung).** Spec (`Status: APPROVED`) und dieser Plan (`Status: APPROVED`) sind freigegeben; Task 1 ist der erste startbare Task.
- **Gate 2 — Offene Fragen O1–O6: ENTSCHIEDEN (2026-12-20, mit Gate 1).** O1 (Maximal-Parallelität ⇒ bestehender Key `max-parallel-agents`, Default aus `lib/config.py`, Deckel 5), O2 (Severity-Politik), O3 (`Write` bleibt), O4 (`Parallel with` beschreibend, Disjunktheit durchsetzend), O5 (Resume-Semantik in der Rule), O6 (Mermaid zwingend) gelten wie vorgeschlagen. Jede spätere Abweichung ändert mindestens einen Task und braucht eine Plan-Revision.
- **Gate 3 — Abhängigkeiten außerhalb dieses Plans:** #1176 ist geliefert (Handback-Zustand vorhanden). #681 und #1113 berühren ebenfalls `agents/1-generic/orchestrator.md` und laufen **nach** Phase 3 (strikt sequentiell, gleiche Datei).
- **Gate 4 — `pipeline_stages`:** `implement: 1` verweist auf Zeile 1 der Task-Übersicht (Agent `developer`, in `allowed_agents` der `implement`-Stage). Weitere `plan-driven`-Stages hat `feature-lifecycle` nicht (`config/role-defaults.yaml:2765-2832`).

## Global Constraints

- **Keine Umsetzung vor `Status: APPROVED`** (Spec und Plan). Dieses Dokument ändert keinen Code und kein Template.
- **Kein neues Ledger-/Checkpoint-/Recovery-Format.** Checkboxen bleiben die menschliche Sicht, `CheckpointStore` die maschinenlesbare Quelle; `--rehydrate` bleibt read-only.
- **Kein neuer Config-Key** (Vorschlag O1): Parallelität wird über `max-parallel-agents` begrenzt (integer 1..5, Default 2; Repo `4`).
- **Kein neues Finding-ID-Schema:** `RVW-YYYY-MM-DD-NNN-<k>` aus `rules/1-generic/se-cascade-review-lifecycle.md:23-25`.
- **Kein neues `FanoutTask`/`FanoutPlan`-Feld und kein A2A-Schema-Change.** Die Matrix-Auswertung erzeugt Gruppen und Fehlerlisten, keine Dataclass-Erweiterung.
- **Kein Provider-Sonderpfad:** kein `if provider == "Name"`; Steuerung nur über `read_only_enforcement` und bestehende Capability-Keys.
- **Keine neue Rule-Datei und kein neuer Rule-Gate-Eintrag:** `rules/1-generic/writing-plans.md` und `rules/1-generic/plan-ledger.md` werden erweitert; `config/rules-presets.yaml` bleibt unverändert.
- **#1181 bleibt unangetastet:** `Bash` im Planner ist **kein** Commit-Grant; die Grant-Logik (`scripts/lib/auto_commit.py:312-339`, K-3) und die Grant-Assertions bleiben inhaltlich gleich.
- **Datei-Ownership ist bindend:** jede Änderung steht im `**Files:**`-Block ihres Tasks; `scripts/check_plan_scope.py --plan <plan> --base origin/main --working-tree` muss grün sein.
- **Sequentialisierung bei Überlappung:** Tasks mit gleicher Datei laufen nie in derselben Welle; die Überlappung steht als `**Conflicts with:**` im Task (T10↔T1, T4↔T6, T6↔T8).
- **TDD und Konventionen:** rot vor grün, ein Commit je Task, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein UTF-8-BOM, keine Closing-Keywords (`Closes`/`Fixes`/`Resolves`). Der Planner committet nicht.
- **Doku-Index:** beide neuen Seiten werden in `docs/INDEX.md` geführt; Statuszellen werden bei jeder Statusänderung nachgezogen.

## File Structure

Vollständige Map (jede Datei genau einem Task zugeordnet).

**Diese Runde (Doku-PR, bereits geschrieben):**

- Create: `docs/specs/2026-12-20-planner-parallel-plan-contract-spec.md` — Spec mit Teilen A–F, IC-1..IC-8, AC-1..AC-18.
- Create: `docs/plans/2026-12-20-planner-parallel-plan-contract-plan.md` — dieser Plan.

**Umsetzung (J-Phase):**

- Modify: `agents/1-generic/planner.md` — Plan-Vertrag (Felder, Mermaid-Matrix, Phasen/PR, Review-Findings, Verification) und read-only Bash-Allowlist; Version `1.9.0`.
- Modify: `config/role-defaults.yaml` — `planner.read_only_bash: true` (Rev. 3, D7): der `Bash` des Planners ist eine read-only argv-Allowlist und deshalb **kein** Commit-Grant.
- Modify: `scripts/lib/auto_commit.py` — `is_read_only_bash()` plus Grant-Floor in `role_commit_authority()`/`effective_commit_authority()` (Rev. 3, D7).
- Modify: `agents/1-generic/orchestrator.md` — Resume-Verweis auf `--rehydrate`/`next_task_ref`, Welle-Abschluss; Version `8.21.0`.
- Modify: `agents/1-generic/_wf-orchestrator-reference.md` — Entscheidungstabelle Plan-Ausführung: Welle, Handback, Resume.
- Modify: `rules/1-generic/writing-plans.md` — Plan-Header, Pflichtfelder, Mermaid-Matrix, Phasen-/PR-Tabelle, Live-Verifikation.
- Modify: `rules/1-generic/plan-ledger.md` — Review-Findings-Rückfluss, Phase-Gate, Resume-Vorrang.
- Modify: `scripts/lib/consistency/spec_plan.py` — Feldgrenzen, Task-Vertrag, Review-Findings-Check.
- Modify: `scripts/lib/config.py` — `DEFAULT_MAX_PARALLEL_AGENTS`/`MAX_PARALLEL_AGENTS_CEILING` als Single Source für Default (2) und Deckel (5) der Parallelität.
- Modify: `scripts/lib/orchestration.py` — `parallel_groups_from_tasks`, `validate_parallel_matrix`.
- Modify: `scripts/lib/plan_ledger.py` — `Review-Findings:`-Block beim Checkbox-Rewrite erhalten.
- Modify: `tests/scenarios/asserts/106-auto-commit-authority-grant.sh` — negatives Beispiel von `planner` auf eine bash-freie Rolle umstellen (Assertion-Absicht unverändert).
- Create: `tests/test_planner_plan_contract.py` — Vertragstests für Template und Rule.
- Create: `tests/test_plan_parallel_matrix.py` — Tests für Parser und Matrix-Validierung.
- Create: `tests/test_plan_review_verification.py` — Tests für Review-Findings und Verification-Pflicht.
- Create: `tests/test_orchestrator_resume_contract.py` — Tests für den Resume-Vertrag im Orchestrator.
- Create: `tests/test_planner_bash_allowlist.py` — Tests für die Bash-Allowlist des Planners.
- Modify: `scripts/lib/sync_pipeline.py` — `no Bash`-Docstring präzisiert (Rev. 3, D8).
- Modify: `tests/test_auto_commit_lib.py` — Grant-Fixture auf `requirements` (Rev. 3, D7).
- Modify: `tests/test_auto_commit_authority_grants.py` — Fixture der inaktiven Grant-Notice (Rev. 3, D7).
- Create: `tests/test_auto_commit_read_only_bash.py` — Tests für `read_only_bash` (Rev. 3, D7): Planner leitet `notify` ab, ist nicht commit-eligible, ein Grant eskaliert nicht.
- Modify: `standalone/agents/orchestrator.md` — generierter Standalone-Render nach Task 8 (Rev. 3, D9).
- Modify: `tests/fixtures/slimming-golden/orchestrator.md` — Slice-Golden nach Task 8 (Rev. 3, D9).
- Modify: `tests/fixtures/slimming-golden/README.md` — Diff-Manifest-Eintrag der Rebaseline (Rev. 3, D9).
- Modify: `tests/fixtures/compact-golden/orchestrator.md` — Compact-Golden nach Task 8 (Rev. 3, D9).
- Modify: `tests/test_context_budgets.py` — Opencode-Pins (`always-loaded`, `harness-roster`) für `full` und `compact` (Rev. 3, D9).
- Modify: `tests/test_opencode_v2_surface.py` — `_FIXTURE_TREES`-Digests der drei Fixture-Bäume (Rev. 3, D9).
- Modify: `tests/test_project_context_injection_render.py` — `_GOLDEN_CORPUS_SHA256` nach der Rebaseline (Rev. 3, D9).
- Modify: `tests/test_template_slimming_equivalence.py` — Rebaseline-Reason-Log (Rev. 3, D9).
- Modify: `standalone/agents/planner.md` — generierter Standalone-Render (Rebaseline).
- Modify: `tests/fixtures/slimming-golden/planner.md` — Slice-Golden (Rebaseline).
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — Render-Hashes (Rebaseline).
- Modify: `.meta-config/generated-file-hashes.json` — Sync-Hashes (Rebaseline).
- Modify: `.meta-config/context-hashes.json` — Kontext-Hashes (Rebaseline).
- Modify: `CHANGELOG.md` — Eintrag zum Plan-Vertrag.
- Modify: `docs/INDEX.md` — Statuszellen von Spec und Plan.

## Parallelisierungs-Matrix

**Wellen (Scheduling).** Eine Welle ist ein Barrieren-Batch: alle Tasks einer Welle laufen gleichzeitig, danach folgt die Barriere.

```mermaid
flowchart TD
  subgraph W1["Welle 1 — 4 parallel"]
    T1["T1 Plan-Vertrag Template+Rule"]
    T3["T3 Rote Tests Matrix"]
    T5["T5 Rote Tests Findings/Verification"]
    T7["T7 Rote Tests Resume"]
  end
  subgraph W2["Welle 2 — 4 parallel"]
    T2["T2 Vertragstests"]
    T4["T4 Matrix-Parser+Validator"]
    T8["T8 Resume implementieren"]
    T9["T9 Rote Tests Planner-Bash"]
  end
  subgraph W3["Welle 3 — 2 parallel"]
    T6["T6 Findings+Verification implementieren"]
    T10["T10 Planner-Bash implementieren"]
  end
  subgraph W4["Welle 4 — 1"]
    T11["T11 Rebaseline"]
  end
  subgraph W5["Welle 5 — 1"]
    T12["T12 Doku + Abschlusspruefung"]
  end
  T1 --> T2
  T3 --> T4
  T5 --> T6
  T7 --> T8
  T9 --> T10
  T1 --> T10
  T1 --> T11
  T4 --> T11
  T8 --> T11
  T10 --> T11
  T2 --> T12
  T4 --> T12
  T6 --> T12
  T8 --> T12
  T11 --> T12
  T6 -. "conflicts (spec_plan.py)" .- T4
  T10 -. "conflicts (planner.md)" .- T1
  T6 -. "conflicts (plan-ledger.md)" .- T8
```

**Gruppen und Grenzen.** `max_parallel = 4` (Repo-Wert `max-parallel-agents: 4`, Schema-Obergrenze 5). Keine Welle überschreitet sie; Welle 1 und 2 sind mit je vier Tasks die einzigen vollen Batches.

| Welle | Tasks | parallel_with | conflicts_with | Batch-Größe | Phase(n) |
|---|---|---|---|---|---|
| 1 | T1, T3, T5, T7 | je untereinander | — (Dateien disjunkt) | 4 | P1, P2, P3 |
| 2 | T2, T4, T8, T9 | je untereinander | T4↔T6, T8↔T6 (nicht in dieser Welle) | 4 | P1, P3, P4 |
| 3 | T6, T10 | T6, T10 | T6↔T4 (erledigt), T6↔T8 (erledigt), T10↔T1 (erledigt) | 2 | P2, P4 |
| 4 | T11 | — | — | 1 | P5 |
| 5 | T12 | — | — | 1 | P5 |

**Warum T1 und T10 nicht gemeinsam laufen:** beide ändern `agents/1-generic/planner.md`; T10 setzt den Vertragsabschnitt aus T1 voraus (die Allowlist steht hinter den Pflichtfeldern). Deshalb `Conflicts with: task-1` bei T10 — die Dateiüberlappung ist der harte Grund, die Reihenfolge der weiche.

## Phasen- und PR-Grenzen

Eine Phase ist genau ein PR. Phasen laufen nur dann parallel, wenn ihre Dateilisten disjunkt sind; P2, P3 und P4 sind das (Plan-Ledger/`spec_plan.py` vs. `orchestrator.md`/`_wf-orchestrator-reference.md` vs. `planner.md`/Szenario 106).

| Phase | PR | Tasks | Gate (alle Punkte nötig) |
|---|---|---|---|
| P1 — Plan-Vertrag und Matrix | PR-1 | T1, T2, T3, T4 | Vertragsfelder + Mermaid-Pflicht in Template und Rule; `spec_plan_parallel_matrix` greift (AC-1..AC-6); `pytest tests/test_planner_plan_contract.py tests/test_plan_parallel_matrix.py` grün |
| P2 — Findings und Live-Verifikation | PR-2 | T5, T6 | Findings überleben den Ledger-Rewrite; Phase-Gate blockt `deferred`; Verification-Pflicht meldet (AC-8..AC-10) |
| P3 — Handback und Resume | PR-3 | T7, T8 | Resume-Verweis, `next_task_ref`, „nie umsortieren", `final-with-open-ledger` (AC-11) |
| P4 — Planner read-only Bash | PR-4 | T9, T10 | `Bash` + exakte Allowlist; Szenario 106 grün (AC-12..AC-14) |
| P5 — Rebaseline und Doku | PR-5 | T11, T12 | `sync.py --validate` grün, Hashes/Goldens aktuell, `docs/INDEX.md` nachgezogen (AC-15, AC-17) |

**Reihenfolge der PRs:** PR-1 zuerst (er definiert den Vertrag). PR-2/PR-3/PR-4 dürfen parallel offen sein (disjunkte Dateien), PR-5 zuletzt. Kein PR-5-Merge vor PR-1..PR-4.

## Task-Übersicht

| # | Task | Agent | Phase | Depends on | Parallel with | Conflicts with | Commit |
|---|---|---|---|---|---|---|---|
| 1 | Plan-Vertrag in Planner-Template und writing-plans-Rule | developer | P1 | — | task-3, task-5, task-7 | task-10 | `docs: define planner plan contract fields` |
| 2 | Vertragstests für Template und Rule | developer | P1 | task-1 | task-4, task-8, task-9 | — | `test: cover planner plan contract fields` |
| 3 | Rote Tests für Parallel-Matrix-Parser und Validator | developer | P1 | — | task-1, task-5, task-7 | — | `test: add failing parallel matrix tests` |
| 4 | Parallel-Matrix-Parser und Validator implementieren | developer | P1 | task-3 | task-2, task-8, task-9 | task-6 | `feat: validate plan parallel matrix` |
| 5 | Rote Tests für Review-Findings und Live-Verifikation | developer | P2 | — | task-1, task-3, task-7 | — | `test: add failing findings and verification tests` |
| 6 | Review-Findings und Verification-Pflicht implementieren | developer | P2 | task-5 | task-10 | task-4, task-8 | `feat: persist review findings in plan tasks` |
| 7 | Rote Tests für Handback- und Resume-Vertrag | developer | P3 | — | task-1, task-3, task-5 | — | `test: add failing orchestrator resume tests` |
| 8 | Handback- und Resume-Vertrag implementieren | developer | P3 | task-7 | task-2, task-4, task-9 | task-6 | `feat: document orchestrator resume via rehydrate` |
| 9 | Rote Tests für die Planner-Bash-Allowlist | developer | P4 | — | task-2, task-4, task-8 | — | `test: add failing planner bash allowlist tests` |
| 10 | Planner-Bash-Allowlist implementieren | developer | P4 | task-9 | task-6 | task-1 | `feat: give planner a read-only bash allowlist` |
| 11 | Rebaseline der generierten Artefakte | developer | P5 | task-1, task-8, task-10 | — | — | `chore: rebaseline planner renders after contract change` |
| 12 | Changelog und Abschlussprüfung | documenter | P5 | task-1, task-2, task-3, task-4, task-5, task-6, task-7, task-8, task-9, task-10, task-11 | — | — | `docs: document planner parallel plan contract` |

## Tasks

### Task 1: Plan-Vertrag in Planner-Template und writing-plans-Rule

**Agent:** developer
**Phase:** P1 · **PR:** PR-1
**Files:**
- Modify: `agents/1-generic/planner.md` — §3-Plan-Template um zehn Pflichtfelder, Abschnitte `## Parallelisierungs-Matrix` (Mermaid), `## Phasen- und PR-Grenzen`, `## Live-Verifikation`; Constraints um „keine Parallelitätsbehauptung ohne Dateidisjunktheit"; Frontmatter `version: "1.8.0"`.
- Modify: `rules/1-generic/writing-plans.md` — identischer Vertrag in der Rule (Plan-Header, Pflichtfelder, Mermaid-Pflicht, Phasen-/PR-Tabelle, Verification-Pflicht, `Files:` vor `Interfaces:` als Blockregel).
**Interfaces:** IC-1, IC-2, IC-3, IC-5. **Produces:** Template-Vertrag mit den Feldern `Agent`, `Files`, `Interfaces`, `Depends on`, `Parallel with`, `Conflicts with`, `Phase`, `PR`, `Review-Findings`, `Verification` sowie die drei Pflichtabschnitte; `rules/1-generic/writing-plans.md` als normative Wiederholung. **Consumes:** bestehendes Template (`agents/1-generic/planner.md:41-66`), bestehende Rule (`rules/1-generic/writing-plans.md:7-28`), IC-2-Präzedenzregel.
**Depends on:** —
**Parallel with:** task-3, task-5, task-7
**Conflicts with:** task-10
**Review-Findings:** — (Ersttask; Befunde aus der Review landen nach der ersten Runde hier als `RVW-…`-IDs)
**Verification:** `python3 -m pytest tests/test_planner_plan_contract.py -q` → rot vor Task 2 (`test_contract_fields_present` schlägt fehl); nach Task 2 grün · `grep -c '\*\*Parallel with:\*\*' rules/1-generic/writing-plans.md` → `1` · `python3 scripts/sync.py --validate` → `0 errors` (Template bleibt unter den Soft-Caps `300` Zeilen / `20 KB`).
- [x] Step 1: Felder und Abschnitte in der Rule `writing-plans` spezifizieren (Vertragstext zuerst, damit das Template nur spiegelt)
- [x] Step 2: Template §3 auf dieselben Felder und Abschnitte umstellen, `Files:` vor `Interfaces:` festschreiben
- [x] Step 3: Constraints ergänzen (Präzedenz `conflicts > depends > parallel > disjunkt`, Mermaid-Pflicht, Verification-Pflicht)
- [x] Step 4: Version auf `1.8.0` bumpen, `python3 scripts/sync.py --validate` beobachten
- [x] Step 5: Commit `docs: define planner plan contract fields`

### Task 2: Vertragstests für Template und Rule

**Agent:** developer
**Phase:** P1 · **PR:** PR-1
**Files:**
- Create: `tests/test_planner_plan_contract.py` — neun Tests: `test_contract_fields_present` (alle zehn Feldnamen in Template und Rule), `test_files_before_interfaces` (Position im Template), `test_mermaid_matrix_required` (`mermaid`-Block im Abschnitt `## Parallelisierungs-Matrix`), `test_phase_table_present` (`| Phase | PR |`), `test_verification_required` (`**Verification:**` mit `→`), `test_precedence_documented` (`conflicts` vor `depends`), `test_planner_version_bumped`, `test_no_placeholder_fields`, `test_template_size_under_soft_cap`.
**Interfaces:** IC-1, IC-3, IC-6. **Produces:** AC-1, AC-6, AC-7, AC-10 als ausführbare Assertions über `agents/1-generic/planner.md` und `rules/1-generic/writing-plans.md`. **Consumes:** Task-1-Vertrag; Muster `tests/test_meta_doctor_role.py` (Text-Assertions auf eine Rollendatei).
**Depends on:** task-1
**Parallel with:** task-4, task-8, task-9
**Conflicts with:** —
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_planner_plan_contract.py -q` → `9 passed` · `python3 -m pytest tests/test_planner_plan_contract.py::test_files_before_interfaces -q` → `1 passed` (Negativprobe: Test schlägt fehl, wenn `**Interfaces:**` vor `**Files:**` steht).
- [x] Step 1: Tests schreiben (rot gegen Task-1-Stand, falls Felder fehlen)
- [x] Step 2: Assertions gegen Task-1-Artefakte grün ziehen
- [x] Step 3: Negativproben je Test belegen (Feld entfernen ⇒ Test rot, danach zurücksetzen)
- [x] Step 4: Commit `test: cover planner plan contract fields`

### Task 3: Rote Tests für Parallel-Matrix-Parser und Validator

**Agent:** developer
**Phase:** P1 · **PR:** PR-1
**Files:**
- Create: `tests/test_plan_parallel_matrix.py` — Tests: `test_parser_stops_files_block_at_new_fields` (Ownership endet an `Parallel with`/`Conflicts with`), `test_overlap_in_group_is_error`, `test_conflicts_in_group_is_error`, `test_group_larger_than_max_parallel_is_error`, `test_depends_inside_group_is_error`, `test_unknown_task_id_is_error`, `test_parallel_groups_transitive_closure`, `test_no_false_positive_on_sequential_plan`.
**Interfaces:** IC-2, IC-8. **Produces:** rote Tests für `parallel_groups_from_tasks`/`validate_parallel_matrix` und für die Parser-Feldgrenzen; Fixtures in `tmp_path`. **Consumes:** `scripts/lib/consistency/spec_plan.py::_parse_plan_tasks`, `scripts/lib/orchestration.py::validate_plan`/`check_plan_file_overlap`, Test-Muster `tests/test_spec_plan_consistency.py:93-190`.
**Depends on:** —
**Parallel with:** task-1, task-5, task-7
**Conflicts with:** —
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_plan_parallel_matrix.py -q` → rot vor Task 4 (`ImportError`/`AttributeError` auf `validate_parallel_matrix`), nach Task 4 grün (`14 passed`; 9 Tests aus Task 3/4 plus 5 Review-Fix-Tests, siehe `## Deviations` D1) · `python3 -m pytest tests/test_plan_parallel_matrix.py::test_overlap_in_group_is_error -q` → beobachtet rot, dann grün.
- [x] Step 1: Fixture-Plan mit zwei überlappenden Tasks bauen
- [x] Step 2: Neun Tests schreiben, inklusive Negativprobe „sequentieller Plan bleibt still" und Regressionsschutz auf den freigegebenen Plan
- [x] Step 3: Roten Lauf beobachten und im Task notieren (`verified: pytest … → failed`)
- [x] Step 4: Commit `test: add failing parallel matrix tests`

### Task 4: Parallel-Matrix-Parser und Validator implementieren

**Agent:** developer
**Phase:** P1 · **PR:** PR-1
**Files:**
- Modify: `scripts/lib/consistency/spec_plan.py` — `_FIELD_HEADER_RE` um `Parallel with|Conflicts with|Phase|PR|Review-Findings|Verification` erweitern; `_parse_plan_tasks` liest die neuen Felder in ein Nebenobjekt; neue Check-Funktion `_check_plan_parallel_matrix` und Verdrahtung in `check_spec_plan_workflow` hinter `_check_plan_graph`; `_resolve_max_parallel` nutzt Default/Deckel aus `scripts/lib/config.py`.
- Modify: `scripts/lib/config.py` — `DEFAULT_MAX_PARALLEL_AGENTS` / `MAX_PARALLEL_AGENTS_CEILING` als Single Source der Literale (Schema-Default 2, Maximum 5).
- Modify: `scripts/lib/orchestration.py` — `parallel_groups_from_tasks(tasks)` und `validate_parallel_matrix(tasks, *, max_parallel)`; Disjunktheit auf den deklarierten `files_touched`-Mengen (`check_plan_file_overlap` bleibt der `FanoutPlan`-Pfad, Deviations D2).
**Interfaces:** IC-2, IC-8. **Produces:** `parallel_groups_from_tasks`, `validate_parallel_matrix`, Check-ID `spec_plan_parallel_matrix` (ERROR) und der Malformed-Teil von `spec_plan_task_contract` (WARNING); Task-ID-Existenz und Transitivität der Gruppen. **Consumes:** `FanoutTask.dependencies`/`files_touched` (`scripts/lib/orchestration.py:96-115`), `find_dependency_errors` (`:193-257`), Parser (`scripts/lib/consistency/spec_plan.py:882-919`).
**Depends on:** task-3
**Parallel with:** task-2, task-8, task-9
**Conflicts with:** task-6
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_plan_parallel_matrix.py -q` → `14 passed` · `python3 -m pytest tests/test_spec_plan_consistency.py -q` → unverändert grün (keine Regression an Bestandsplänen) · `python3 -m pytest tests/test_orchestration_contract.py -q` → grün · `grep -n "if provider" scripts/lib/orchestration.py scripts/lib/consistency/spec_plan.py` → keine Treffer.
- [x] Step 1: Feldgrenzen im Parser erweitern, Feldwerte einsammeln (ohne Dataclass-Änderung)
- [x] Step 2: `parallel_groups_from_tasks` mit transitiver Hülle implementieren
- [x] Step 3: `validate_parallel_matrix` mit den fünf Prüfungen (a)–(e) implementieren, fail-soft — (a) auf den **deklarierten** `Files:`-Mengen, nicht über `check_plan_file_overlap` (Deviations D2)
- [x] Step 4: Check in `check_spec_plan_workflow` verdrahten, Severity ERROR
- [x] Step 5: `_resolve_max_parallel` auf Default/Deckel aus `lib/config.py` umstellen (kein Modul-Literal, Klemmung auf 5) und den Malformed-Teil von `spec_plan_task_contract` ergänzen
- [x] Step 6: Regressionstest über `docs/plans/*.md` belegen (keine neuen ERROR)
- [x] Step 7: Commit `feat: validate plan parallel matrix`

### Task 5: Rote Tests für Review-Findings und Live-Verifikation

**Agent:** developer
**Phase:** P2 · **PR:** PR-2
**Files:**
- Create: `tests/test_plan_review_verification.py` — Tests: `test_update_plan_ledger_preserves_review_findings`, `test_unknown_rvw_id_warns`, `test_deferred_finding_blocks_phase_close`, `test_missing_verification_warns`, `test_verification_without_expectation_warns`, `test_task_without_phase_warns`, `test_task_without_pr_warns`, `test_task_missing_from_phase_table_warns`, `test_missing_mermaid_matrix_warns`, `test_legacy_plan_without_new_fields_stays_silent`.
**Interfaces:** IC-4, IC-5, IC-8. **Produces:** rote Tests für den Findings-Block-Erhalt im Ledger-Writer und für `spec_plan_review_findings`/`spec_plan_task_contract`. **Consumes:** `scripts/lib/plan_ledger.py::--update-plan-ledger`, `scripts/lib/consistency/spec_plan.py::check_spec_plan_workflow`, Test-Muster `tests/test_plan_ledger.py`.
**Depends on:** —
**Parallel with:** task-1, task-3, task-7
**Conflicts with:** —
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_plan_review_verification.py -q` → rot vor Task 6 (`6 failed`), nach Task 6 `10 passed` · `python3 -m pytest tests/test_plan_ledger.py -q` → grün (Bestand unverändert).
- [x] Step 1: Fixture-Plan mit `Review-Findings`-Block und `Verification`-Zeile bauen
- [x] Step 2: Zehn Tests schreiben (AC-6/AC-7-Hälften und Legacy-Stillhalte-Test eingeschlossen)
- [x] Step 3: Roten Lauf beobachten und notieren
- [x] Step 4: Commit `test: add failing findings and verification tests`

### Task 6: Review-Findings und Verification-Pflicht implementieren

**Agent:** developer
**Phase:** P2 · **PR:** PR-2
**Files:**
- Modify: `scripts/lib/plan_ledger.py` — `Review-Findings:`-Block beim Checkbox-Rewrite byte-gleich erhalten; Blockgrenzen über die Feld-Header aus `spec_plan.py`.
- Modify: `rules/1-generic/plan-ledger.md` — Rückfluss-Regel (Quell-Task + Ziel-Task), Dispositionen `fixed|accepted|deferred`, Phase-Gate „kein Abschluss mit `deferred`", Verweis auf IC-5-Verifikationszeile.
- Modify: `scripts/lib/consistency/spec_plan.py` — Checks `spec_plan_review_findings` (WARNING; Phase-Abschluss mit `deferred` → ERROR) und `spec_plan_task_contract` (WARNING) verdrahten; der Task-Vertrag-Check wird um die AC-6/AC-7/AC-10-Hälften erweitert: fehlender `mermaid`-Block im Abschnitt `## Parallelisierungs-Matrix`, fehlendes `Phase:`/`PR:`, Task fehlt in der Phasen-Tabelle, fehlende `Verification:`/`→`-Erwartung, `Files:` nach `Interfaces:`.
**Interfaces:** IC-4, IC-5, IC-8. **Produces:** Findings-Erhalt im Writer, zwei neue Check-IDs, Phase-Gate-Regel in der Rule; `spec_plan_task_contract` deckt damit AC-6/AC-7 vollständig ab (Rev. 2, Review-Finding F4). **Consumes:** Task-4-Feldparser samt Malformed-Teil des Task-Vertrag-Checks, `RVW`-Format aus `rules/1-generic/se-cascade-review-lifecycle.md:23-25`, `task-review.max-rounds: 4`.
**Depends on:** task-5
**Parallel with:** task-10
**Conflicts with:** task-4, task-8
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_plan_review_verification.py -q` → `10 passed` · `python3 -m pytest tests/test_plan_ledger.py tests/test_spec_plan_consistency.py tests/test_plan_parallel_matrix.py -q` → grün · `python3 scripts/sync.py --validate` → `0 errors`.
- [x] Step 1: Blockgrenzen im Writer implementieren (Findings bleiben unverändert)
- [x] Step 2: Beide Checks implementieren und verdrahten (Severity gemäß O2-Vorschlag), Task-Vertrag-Check um AC-6/AC-7/AC-10-Hälften erweitern
- [x] Step 3: Rule-Abschnitt schreiben (Rückfluss, Dispositionen, Phase-Gate)
- [x] Step 4: Negativprobe belegen (Findings-Block entfernen ⇒ Test rot)
- [x] Step 5: Commit `feat: persist review findings in plan tasks`

### Task 7: Rote Tests für Handback- und Resume-Vertrag

**Agent:** developer
**Phase:** P3 · **PR:** PR-3
**Files:**
- Create: `tests/test_orchestrator_resume_contract.py` — Tests: `test_resume_references_rehydrate`, `test_resume_references_next_task_ref`, `test_resume_forbids_reordering`, `test_waiting_is_not_terminal`, `test_final_with_open_ledger_is_violation`, `test_resume_writes_nothing`.
**Interfaces:** IC-6. **Produces:** rote Tests für den Resume-Vertrag in `agents/1-generic/orchestrator.md`, `_wf-orchestrator-reference.md` und `rules/1-generic/plan-ledger.md`. **Consumes:** bestehender Handback-Contract (`agents/1-generic/orchestrator.md:468-505`), `rules/1-generic/session-recovery.md:9-40`, Muster `tests/test_orchestrator_handback*`-Tests der #1176-Umsetzung.
**Depends on:** —
**Parallel with:** task-1, task-3, task-5
**Conflicts with:** —
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_orchestrator_resume_contract.py -q` → rot vor Task 8, nach Task 8 `6 passed` · `python3 -m pytest tests/test_orchestrator_handback_contract.py -q` → grün (kein #1176-Regress am Handback-Contract).
- [x] Step 1: Bestehende Handback-Tests lokalisieren und als Muster lesen
- [x] Step 2: Sechs Tests schreiben (inklusive „Resume schreibt nichts")
- [x] Step 3: Roten Lauf beobachten und notieren
- [x] Step 4: Commit `test: add failing orchestrator resume tests`

### Task 8: Handback- und Resume-Vertrag implementieren

**Agent:** developer
**Phase:** P3 · **PR:** PR-3
**Files:**
- Modify: `agents/1-generic/orchestrator.md` — §7/§9: Welle-Abschluss (`waiting`/`final`), Resume über `python3 scripts/sync.py --rehydrate` + `next_task_ref`, „nie umsortieren, nie überspringen", Verweis auf `final-with-open-ledger`; Output-Contract um `PLAN_RESUME`-Feld ergänzen; Version `8.21.0`.
- Modify: `agents/1-generic/_wf-orchestrator-reference.md` — Entscheidungstabelle: Welle, Handback-Zustand, Resume-Einstieg, was der Orchestrator nicht selbst entscheidet.
- Modify: `rules/1-generic/plan-ledger.md` — Abschnitt „Resume-Vorrang" (Semantik-Owner gemäß O5) mit Verweis auf `--rehydrate` und `next_task_ref`.
**Interfaces:** IC-6, IC-3. **Produces:** Resume-Vertrag (Einstiegspunkt, Reihenfolgeverbot, Fail-closed bei unklarem `next_task_ref`), `PLAN_RESUME`-Feld im Output-Contract. **Consumes:** `HANDOFF_STATE`-Contract (#1176), `scripts/lib/rehydrate.py::rehydrate`, `find_resumable_session`/`build_resume_context`, Phase-/Wellenbegriff aus IC-3.
**Depends on:** task-7
**Parallel with:** task-2, task-4, task-9
**Conflicts with:** task-6
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_orchestrator_resume_contract.py -q` → `6 passed` · `python3 scripts/sync.py --validate` → `0 errors` · `python3 -m pytest tests/test_spec_plan_conditional_flag.py -q` → grün (Orchestrator-Render unverändert in den Cond-Zweigen).
- [x] Step 1: Resume-Abschnitt im Orchestrator schreiben (Mechanik + Verweise)
- [x] Step 2: Semantik in der `plan-ledger`-Rule verankern (keine Doppelpflege)
- [x] Step 3: `PLAN_RESUME` im Output-Contract ergänzen
- [x] Step 4: Referenz-Doku nachziehen, Version bumpen
- [x] Step 5: Commit `feat: document orchestrator resume via rehydrate`

### Task 9: Rote Tests für die Planner-Bash-Allowlist

**Agent:** developer
**Phase:** P4 · **PR:** PR-4
**Files:**
- Create: `tests/test_planner_bash_allowlist.py` — Tests: `test_bash_in_frontmatter`, `test_allowlist_block_present` (Fenced-Block hinter `## Bash allowlist (exact argv forms)`), `test_allowlist_has_no_mutating_git`, `test_allowlist_has_no_shell_metacharacters`, `test_forbidden_list_documented` (`bash -c`, `eval`, `xargs`, `sed -i`, `rm`, `pip`, `curl`), `test_convention_boundary_named`, `test_no_commit_grant_claim`.
**Interfaces:** IC-7, IC-8. **Produces:** AC-12/AC-13 als ausführbare Assertions; Negativliste als Test. **Consumes:** Allowlist-Muster `agents/1-generic/meta-doctor.md:49-73`, Extraktions-Regex `tests/test_meta_doctor_role.py:74`.
**Depends on:** —
**Parallel with:** task-2, task-4, task-8
**Conflicts with:** —
**Review-Findings:** —
**Verification:** `python3 -m pytest tests/test_planner_bash_allowlist.py -q` → rot vor Task 10, nach Task 10 `7 passed` · Negativprobe `grep -c "git commit" <allowlist>` → `0`.
- [x] Step 1: Block-Extraktion aus dem meta-doctor-Test übernehmen
- [x] Step 2: Sieben Tests schreiben (inklusive Metazeichen-Negativliste)
- [x] Step 3: Roten Lauf beobachten und notieren
- [x] Step 4: Commit `test: add failing planner bash allowlist tests`

### Task 10: Planner-Bash-Allowlist implementieren

**Agent:** developer
**Phase:** P4 · **PR:** PR-4
**Files:**
- Modify: `agents/1-generic/planner.md` — Frontmatter `- Bash`; Abschnitt `## Bash allowlist (exact argv forms)` mit Fenced-Text (15 Formen), Regeln (`<N>` 1..50, `<rel-path>` ohne `..`), Verbotsliste, Einstufung als **Convention boundary** mit provider-abhängiger Laufzeitgrenze; Degradationssatz, wenn kein `Bash` verfügbar ist.
- Modify: `config/role-defaults.yaml` — `planner.read_only_bash: true` (Rev. 3, D7): der deklarierte Bash ist read-only und damit kein Commit-Grant.
- Modify: `scripts/lib/auto_commit.py` — `is_read_only_bash()` und der Grant-Floor (Rev. 3, D7); Vorbild `report_write_only`.
- Modify: `scripts/lib/sync_pipeline.py` — Docstring-Klarstellung, dass `no Bash` „nicht direct" bedeutet und `read_only_bash`-Rollen einschließt (Rev. 3, D8; Literal byte-stabil).
- Modify: `tests/test_auto_commit_lib.py` — Grant-Fixture nutzt `requirements` statt `planner` (Rev. 3, D7: ein Grant auf eine `read_only_bash`-Rolle ist ein Verstoß).
- Modify: `tests/test_auto_commit_authority_grants.py` — dasselbe Fixture für die D22-Notice (Rev. 3, D7).
- Create: `tests/test_auto_commit_read_only_bash.py` — zehn Tests: abgeleitete Authority `notify`, nicht eligible, Ehrlichkeits-Check (`Bash` nötig, `*` nie read-only), Grant eskaliert nicht, Grant-Verstoß gemeldet, Allowlist ohne Planner (Rev. 3, D7).
- Modify: `tests/scenarios/asserts/106-auto-commit-authority-grant.sh` — negatives Beispiel von `.claude/agents/planner.md` auf eine bash-freie Rolle umstellen; die #1181-Assertions (`Bash` nur bei Grant, Grant-Line nur bei Grant) inhaltlich unverändert lassen.
**Interfaces:** IC-7. **Produces:** Planner mit `Bash` + exakter argv-Allowlist; unveränderter #1181-Vertrag; grünes Szenario 106. **Consumes:** Task-1-Vertragsabschnitte (Position der Allowlist), `scripts/lib/auto_commit.py:312-339` (K-3), `config/provider-capabilities.yaml:521`/`:662`.
**Depends on:** task-9
**Parallel with:** task-6
**Conflicts with:** task-1
**Review-Findings:** — (R1 aus der Spec ist hier der Prüfpunkt: Szenario 106 muss grün bleiben)
**Verification:** `python3 -m pytest tests/test_planner_bash_allowlist.py -q` → `7 passed` · `bash tests/scenarios/asserts/106-auto-commit-authority-grant.sh` → `ok` (bzw. der dokumentierte Szenario-Runner) · `python3 scripts/sync.py --validate` → `0 errors` · `python3 scripts/sync.py --dry-run` → `planner.md`-Render enthält `Bash` (Diff beobachtet).
- [x] Step 1: `Bash` ins Frontmatter, Allowlist-Abschnitt schreiben (Format wie meta-doctor)
- [x] Step 2: Verbotsliste und Einstufung (Convention boundary, `read_only_enforcement`) dokumentieren
- [x] Step 3: Degradationssatz für Provider ohne `Bash` ergänzen
- [x] Step 4: Szenario 106 anpassen, grün beobachten
- [x] Step 5: Commit `feat: give planner a read-only bash allowlist`

### Task 11: Rebaseline der generierten Artefakte

**Agent:** developer
**Phase:** P5 · **PR:** PR-5
**Files:**
- Modify: `standalone/agents/planner.md` — Standalone-Render nachziehen.
- Modify: `standalone/agents/orchestrator.md` — Standalone-Render nach Task 8 (Rev. 3, D9).
- Modify: `tests/fixtures/slimming-golden/planner.md` — Slice-Golden nachziehen.
- Modify: `tests/fixtures/slimming-golden/orchestrator.md` — Slice-Golden nach Task 8 (Rev. 3, D9).
- Modify: `tests/fixtures/slimming-golden/README.md` — Diff-Manifest-Eintrag der Rebaseline (Rev. 3, D9).
- Modify: `tests/fixtures/compact-golden/orchestrator.md` — Compact-Golden nach Task 8 (Rev. 3, D9).
- Modify: `tests/fixtures/ac01-baseline/hashes.json` — Render-Hashes des Planners aktualisieren.
- Modify: `.meta-config/generated-file-hashes.json` — Sync-Hashes aktualisieren.
- Modify: `.meta-config/context-hashes.json` — Kontext-Hashes aktualisieren (unverändert, geprüft).
- Modify: `tests/test_context_budgets.py` — Opencode-Pins `full`/`compact` (Rev. 3, D9).
- Modify: `tests/test_opencode_v2_surface.py` — `_FIXTURE_TREES`-Digests (Rev. 3, D9).
- Modify: `tests/test_project_context_injection_render.py` — `_GOLDEN_CORPUS_SHA256` (Rev. 3, D9).
- Modify: `tests/test_template_slimming_equivalence.py` — Rebaseline-Reason-Log (Rev. 3, D9).
**Interfaces:** IC-1, IC-7. **Produces:** konsistenter generierter Stand für alle Planner-Render; AC-15. **Consumes:** Task-1/Task-8/Task-10-Templates, `scripts/sync.py` (Render/Hashes), `scripts/lib/consistency/template_size.py`.
**Depends on:** task-1, task-8, task-10
**Parallel with:** —
**Conflicts with:** —
**Review-Findings:** —
**Verification:** `python3 scripts/sync.py --validate` → `0 errors` · `python3 scripts/sync.py --check` → kein Drift (`0` Abweichungen) · `python3 -m pytest tests/test_template_slimming_equivalence.py -q` → grün · `git diff --stat` → nur die fünf genannten Dateien.
- [x] Step 1: `sync.py`-Lauf erzeugen, Render-Diffs prüfen (nur Planner betroffen)
- [x] Step 2: Goldens und beide Hash-Dateien aktualisieren
- [x] Step 3: `--check`-Drift auf `0` belegen
- [x] Step 4: Commit `chore: rebaseline planner renders after contract change`

### Task 12: Changelog und Abschlussprüfung

**Agent:** documenter
**Phase:** P5 · **PR:** PR-5
**Files:**
- Modify: `CHANGELOG.md` — Eintrag zum Plan-Vertrag (#1004 A–F), inklusive Szenario-106-Anpassung und Convention-boundary-Einstufung.
- Modify: `docs/INDEX.md` — Statuszellen von Spec und Plan auf den finalen Stand; Link, Titel und Datum bleiben.
**Interfaces:** IC-1..IC-8 (Abschlussbericht). **Produces:** Changelog-Eintrag, korrekte Index-Statuszellen, Abschluss-Evidenz (AC-17/AC-18). **Consumes:** alle vorherigen Tasks, `scripts/consistency-check.py`, `scripts/doc-index-check.py`.
**Depends on:** task-1, task-2, task-3, task-4, task-5, task-6, task-7, task-8, task-9, task-10, task-11
**Parallel with:** —
**Conflicts with:** —
**Review-Findings:** — (Abschluss-Task; offene Befunde aus P1–P4 müssen hier `fixed` oder begründet `deferred` sein)
**Verification:** `python3 scripts/consistency-check.py` → `0 errors` · `python3 scripts/doc-index-check.py --index docs/INDEX.md` → `0 errors` · `python3 -m pytest tests/test_spec_plan_consistency.py tests/test_planner_plan_contract.py tests/test_plan_parallel_matrix.py tests/test_plan_review_verification.py tests/test_orchestrator_resume_contract.py tests/test_planner_bash_allowlist.py -q` → alle grün · `python3 scripts/check_plan_scope.py --plan docs/plans/2026-12-20-planner-parallel-plan-contract-plan.md --base origin/main --working-tree` → `0`.
- [x] Step 1: Changelog-Eintrag schreiben
- [x] Step 2: Index-Statuszellen nachziehen
- [x] Step 3: Abschlussbefehle ausführen und Ergebnisse notieren
- [x] Step 4: Commit `docs: document planner parallel plan contract`

## Review-Gates

- **Zwei Stufen, unverändert:** Stufe 1 Requirement-Treue (`task-req-review-loop`, Critic `validator`), Stufe 2 Qualität (`task-quality-review-loop`, Critic `code-reviewer`), je `max_iterations: 2`, aggregiert `task-review.max-rounds: 4` (`rules/1-generic/plan-ledger.md:11-23`).
- **Befund-Rückfluss:** Jeder Befund erhält eine `RVW-YYYY-MM-DD-NNN-<k>`-ID und wird im **Quell-Task** unter `Review-Findings:` mit Disposition und Ziel-Task eingetragen (IC-4). Das ist der erste reale Anwendungsfall des neuen Feldes — der Plan testet sich selbst.
- **Cap erreicht:** kein weiteres Iterieren; der Task bleibt offen, der Befund `deferred`, die Phase schließt nicht, Meldung an `main_chat`.
- **Phasen-Review:** Vor jedem Phasen-PR prüft `validator` den Phasen-Gate (IC-3): alle Tasks `success`, jede `Verification:` beobachtet, keine offenen Befunde.

## Handback und Resume (Teil E, operativ)

- **Nach jeder Welle** endet der Orchestrator-Turn mit `HANDOFF_STATE: waiting`, solange Reports offen sind, und nennt `plan_ref`, offene `task_id`s und offene Reports. `waiting` ist nicht terminal (`agents/1-generic/orchestrator.md:322`).
- **Beim nächsten Turn** wird ausschließlich über `python3 scripts/sync.py --rehydrate` aufgesetzt; `next_task_ref` bestimmt den Einstieg. Fortsetzung nur an dieser Stelle, nie umsortiert, nie übersprungen; unklarer Stand ⇒ Meldung an `main_chat` (fail-closed).
- **`final`** nur mit geschlossenem Ledger; sonst ist es der bestehende Verstoß `final-with-open-ledger` und wird als ERROR berichtet, nicht als Erfolg zusammengefasst.

## Self-Review

**Abdeckung der Acceptance Criteria:**

| AC | Task(s) |
|---|---|
| AC-1 | 1, 2 |
| AC-2, AC-3, AC-4, AC-5 | 3, 4 |
| AC-6 | 1, 2, 5, 6 |
| AC-7 | 1, 2, 5, 6 |
| AC-8, AC-9 | 5, 6 |
| AC-10 | 1, 5, 6 |
| AC-11 | 7, 8 |
| AC-12, AC-13 | 9, 10 |
| AC-14 | 10 |
| AC-15 | 11 |
| AC-16 | 4, 6 |
| AC-17 | 12 |
| AC-18 | dieser Plan selbst (Prüfung im Review-Gate) |

**Prüfpunkte:**

- Jeder Task nennt genau eine Rolle, exakte Pfade, eine `Verification:`-Zeile mit Erwartung und einen Commit-Betreff.
- Jede Datei ist genau einmal als `Create:`/`Modify:` owned; keine Datei erscheint in zwei Tasks derselben Welle. Überlappungen sind als `Conflicts with` deklariert (T10↔T1, T4↔T6, T6↔T8).
- Keine Welle überschreitet `max_parallel = 4` (Wellen 1 und 2 je vier, Welle 3 zwei, Wellen 4/5 je einer).
- Jede Phase hat einen PR und ein Gate; die PR-Reihenfolge respektiert die Dateikonflikte.
- Kein Platzhalter, kein leeres Pflichtfeld, kein leerer `Interfaces:`-Block; die offenen Fragen der Spec (O1–O6) sind mit Gate 1 entschieden und blockieren nichts mehr.
- Gate 1 ist geschlossen (2026-12-20, User-Entscheidung): Task 1 ist der erste startbare Task.
- Die Umsetzung testet den Vertrag an sich selbst: Task 6 macht `Review-Findings` zum Pflichtfeld, und dieser Plan führt es ab der ersten Review-Runde.

## Deviations

Abweichungen des implementierten Stands (Phasen 1–2, Commits `c8099501`, `5d92ee71`, `fc66a926`, `5c1c7306`, `7816dfc4`) vom ursprünglichen Plantext Rev. 1. Sie sind hier festgehalten, statt den Plan rückwirkend als exakt zu lesen.

| ID | Rev.-1-Aussage | Umsetzung (Ist) | Grund / Folge |
|---|---|---|---|
| D1 | Task 3/4 verlangen „acht Tests" und `8 passed` in `tests/test_plan_parallel_matrix.py`. | **Neun** Tests aus Tasks 3/4 (zusätzlich `test_approved_plan_has_no_matrix_errors` als Regressionsschutz gegen einen Check, der den eigenen Vertragsplan verwirft) plus **fünf** Review-Fix-Tests (F5/F6: `test_malformed_parallel_value_warns`, `test_malformed_conflicts_and_empty_values_warn`, `test_none_marker_and_legacy_plan_stay_silent`, `test_max_parallel_default_comes_from_config_default`, `test_max_parallel_is_clamped_to_schema_ceiling`) = **14 passed**. | Review-Findings F3 (Zahl war schon vor der Umsetzung falsch) und F5/F6 (neue Checks brauchen Tests). Task-3/4-Verifikation ist auf `14 passed` nachgezogen. |
| D2 | IC-2(a): Disjunktheit „über `check_plan_file_overlap`-Projektion". | Geprüft werden die **deklarierten `Files:`-Mengen** (`PlanTaskContract.files_touched`), nicht die kopplungsbewusste `check_plan_file_overlap`-Analyse. | `check_plan_file_overlap` meldet auch Import-/Doku-Verweise und hätte den freigegebenen Plan selbst verworfen (Task 4 editiert `scripts/lib/orchestration.py`, Task 8 `orchestrator.md`, das darauf verweist). `check_plan_file_overlap` bleibt unverändert der Pfad der `FanoutPlan`-Ausführung. Spec IC-2(a) und `rules/1-generic/writing-plans.md` sind entsprechend präzisiert. |
| D3 | `spec_plan_task_contract` deckt laut IC-8 das ganze Task-Feld-Set ab. | In Phase 1 implementiert: **nur** der Malformed-Teil von `Parallel with`/`Conflicts with` (Wert ohne Task-ID, leeres Feld) als WARNING, plus das Gate „nur Pläne mit IC-1-Feldern werden geprüft" (R3). Die AC-6/AC-7/AC-10-Hälften (Mermaid-Pflicht, fehlendes `Phase:`/`PR:`, Phasen-Tabellen-Zugehörigkeit, `Verification:`-Pflicht, `Files:` nach `Interfaces:`) bleiben **Task 6**. | Review-Finding F5 verlangt den Malformed-Teil in Phase 1; F4 verlangt einen implementierenden Task für die restlichen AC-Hälften — Task 6 ist dafür erweitert (Scope unten). |
| D4 | IC-2 „Obergrenze": `max_parallel` kommt aus `max-parallel-agents`. | Default und Deckel werden aus `scripts/lib/config.py` importiert (`DEFAULT_MAX_PARALLEL_AGENTS = 2`, `MAX_PARALLEL_AGENTS_CEILING = 5`); der frühere Modul-Default in `spec_plan.py` ist entfernt, und ein Config-Wert über 5 wird auf 5 geklemmt. | Review-Finding F6 (doppeltes Literal, fehlender Deckel). |
| D5 | IC-3: Phasen werden über den rohen `Phase:`-Wert gruppiert, und die Struktur-Prüfung startet nur bei einem `Phase:`-Feld. | Phasen vergleichen über einen normalisierten Schlüssel (`P1` == `P1 — Demo`); die Struktur-Prüfung startet zusätzlich bei vorhandener `## Parallelisierungs-Matrix` oder Phasen-Tabelle. | Phase-2-Review F2/F4: ohne Schlüssel schließt eine dekorierte Teilgruppe vorzeitig (falscher ERROR); ohne Sektions-Gate bleibt ein Plan mit Matrix/Tabelle, dessen Tasks `Phase:` vergessen haben, ungeprüft. |
| D6 | Task 6: der Writer sichert den `Review-Findings:`-Erhalt mit einem Vergleich der beiden Checkbox-Substitutionen. | Nachbedingung am **fertigen Dokument**: nur Marker-Zustand, `Status:`-Zeile und `approved-by:`-Provenienz dürfen sich ändern, sonst `ledger-rewrite-changed-content`; gilt auch für `--status`. | Phase-2-Review F5: der alte Vergleich war tautologisch (beide Seiten entstanden durch dieselbe Ersetzung) und deckte den Status-Pfad nicht ab. |
| D7 | Global Constraint: „#1181 bleibt unangetastet: `Bash` im Planner ist **kein** Commit-Grant"; Task 10 nennt keine Rollen-Defaults und keinen `auto_commit.py`-Change. | **Nutzerentscheidung A (2026-12-21):** neue Rollen-Default `read_only_bash: true` für `planner`; `scripts/lib/auto_commit.py` erhält `is_read_only_bash()` — `role_commit_authority()` leitet ohne diesen Bash `notify` ab (statt `direct`), `effective_commit_authority()` lässt einen Grant nicht eskalieren, `authority_override_violations()` meldet einen Grant auf eine `read_only_bash`-Rolle. Vorbild ist `report_write_only` (`none`). Der Planner-Render erklärt die Einstufung zusätzlich im Allowlist-Abschnitt. | Der Constraint-Text war nur eine Absichtserklärung: mit `Bash` + `Write` leitete die Kaskade `direct` ab, der Planner wanderte in `.meta-config/auto-commit-allowlist.json` und erhielt einen Commit-Block — der Vertrag verletzte sich selbst. Die Allowlist fällt damit byte-gleich auf `HEAD` zurück (`planner` wieder draußen), Szenario 106 bleibt grün, und `tests/scenarios/asserts/106-auto-commit-authority-grant.sh` braucht nur die bereits geplante Rollenverschiebung. |
| D8 | Task 10 verschiebt das negative Szenario-106-Beispiel; die Planner-Version bleibt bei `1.8.0`, und die Schrumpf-Warnung nennt den Planner `(no Bash)`. | Szenario 106 nutzt jetzt `.claude/agents/orchestrator.md` als bash-freie Negativrolle; `tests/test_planner_plan_contract.py` pinnt die Planner-Version als **Gleichheit** `== 1.9.0` (Rev. 3, Review-Follow-up: die zwischenzeitliche Untergrenze `>= 1.8.0` war zu schwach — ein unbemerkter Versionssprung hätte eine Rechte-Erweiterung ohne geprüften Pin durchgelassen); die Schrumpf-Warnung nennt den Planner wieder `(no Bash)`, weil das Reason-Literal byte-stabil „abgeleitete Authority nicht direct" bedeutet (Docstring von `_sync_stage_auto_commit_allowlist` um `read_only_bash` ergänzt, kein neues Vokabular). | Teil F bumpt den Planner legitim auf `1.9.0` (Allowlist + `Bash`); ein Gleichheits-Pin auf `1.8.0` wäre in derselben Änderung falsch, ein Gleichheits-Pin auf `1.9.0` ist die richtige Auflösung. Das Reason-Literal ist laut Spec §4.6 byte-stabil und wird nicht erweitert (keine Konsumenten-Breakage). |
| D9 | Task 11 nennt fünf Dateien und `git diff --stat → nur die fünf genannten Dateien`; Kontext-Ceilings sind nicht erwähnt. | Rebaseline-Umfang ist größer, weil Task 8 den Orchestrator ändert: `standalone/agents/orchestrator.md`, `tests/fixtures/slimming-golden/orchestrator.md`, `tests/fixtures/compact-golden/orchestrator.md`, `tests/fixtures/slimming-golden/README.md` (Diff-Manifest), `tests/test_template_slimming_equivalence.py` (Reason-Log), `tests/test_project_context_injection_render.py` (`_GOLDEN_CORPUS_SHA256`), `tests/test_opencode_v2_surface.py` (`_FIXTURE_TREES`) und `tests/test_context_budgets.py` (nur Opencode-Pins, `full` + `compact`). `.meta-config/context-hashes.json` blieb unverändert (gemessen). | Task 8 war in Rev. 2 ohne Golden-/Digest-Folgedateien geplant — die Rebaseline kann sie nicht ignorieren. Die Ceilings wurden nur dort nachgezogen, wo sie die Toleranz überschreiten (Opencode: +4.813 `full` / +4.782 `compact`, davon +2.189/+2.152 **ererbt** aus `97d5794d`, aus einem sauberen `git archive` nachgemessen, und +2.624 aus #1004); alle anderen Einträge bleiben laut Datei-Politik innerhalb der Toleranz unangetastet. |

## Trace-Anker

`spec-id: SPEC-planner-parallel-plan-contract`

- Spec: `docs/specs/2026-12-20-planner-parallel-plan-contract-spec.md`
- Issue: #1004 (Teile A–F)
- Offene Fragen, die Gate 2 bilden: O1–O6 (Spec, Abschnitt „Offene Fragen und Risiken")
