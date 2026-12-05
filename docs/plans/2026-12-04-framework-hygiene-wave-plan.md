---
pipeline_stages:
  implement: 3   # Stage `implement` (plan-driven) -> Schritt 3 = Task 3 (Detektor, Agent: developer);
                 # Tasks 3/4/7/10/13/16-18/21-25 sind die Implementierungs-Tasks dieser Welle.
status: geplant
date: 2026-12-04
rev: 2 (Sequencing-Korrektur: 6 grüne PRs, A2b als eigener PR verworfen)
spec-id: SPEC-framework-hygiene-wave-2026-12-04
klasse: XL (Welle) — je PR: A1a S (3), A1b L (20), A1c L (19), A1d M (15), B L (18), C M (8)
base-commit: fa3c522e
branches:
  - fix/hygiene-1441-a1-2026-12-04
  - fix/hygiene-1441-b1-2026-12-04
  - fix/hygiene-1441-b2-2026-12-04
  - fix/hygiene-1441-b3-2026-12-04
  - fix/hygiene-1442-2026-12-04
  - fix/hygiene-1444-1445-2026-12-04
closes:
  - "#1441"
  - "#1442"
  - "#1444"
  - "#1445"
refs:
  - "#1441"
  - "#1443"
---

# Framework-Hygiene-Welle (2026-12-04) — Implementation Plan

> Status: **geplant**, Plan-Rev. 2 (2026-12-04). Spec `APPROVED` Rev. 1.4.
> **Sechs sequenzielle PRs**, jeder einzeln grün mergbar: A1a → A1b → A1c → A1d → B → C,
> plus Issue-Schließung #1443 ohne Code. Kein `VERSION`-/`CHANGELOG`-/
> `agent-meta-version`-Bump (ADR-6). Kein `isolation: "worktree"`.

> **Plan-Rev. 2 — Sequencing-Korrektur (bindend).** Rev. 1 schnitt #1441 in A1 (Quellseite) /
> A2a (Golden/Hashes) / A2b (`standalone/`) und nahm an, A1 sei allein grün. Das ist falsch:
> `tests/test_ac01_render_identity.py` läuft in `HEAVY_FIXTURE_SHARD_1`
> (`.github/workflows/orchestration-test.yml:130-133`) und `on: pull_request` (`:154-157`,
> ohne `paths:`-Filter). Zusätzlich läuft `tests/test_standalone_export_in_sync.py` in den
> Remainder-Shards (`:392-394`) und assertiert `sync.py --render-standalone --check` == 0
> (`test_standalone_export_in_sync.py:14-22`). Ein PR, der Template-Bodies ändert, ist ohne
> Golden-, Hash- **und** `standalone/`-Rebaseline rot. A2a konnte daher nicht vor A1 grün
> werden, und ein reiner `standalone/`-PR (A2b) ist nicht grün, weil die Batches davor schon
> veraltete Exporte hinterlassen. Rev. 2 verteilt dieselben 47 Dateien auf **vier** #1441-PRs,
> von denen **jeder** seine abgeleiteten Flächen selbst mitbringt.
>
> **Abweichung von Q1 (Spec Rev. 1.4):** #1441 wird in **4** statt 3 PRs geliefert
> (A1a + drei Template-Batches). Grund: „merge only green" ist nicht verhandelbar, 47 Dateien
> reißen die 20er-Grenze, und `standalone/` ist kein separat grün mergbarer Schnitt.
> **Spec-Rev. 1.5 nötig** (Folge-Aufgabe, **nicht** in diesem Plan): Dateilisten
> A1/A2a/A2b → A1a/A1b/A1c/A1d, AC-1441.1-Tag `[PR-A2a]` → `[PR-A1d]`,
> AC-1441.8/.12/.13 auf die Batch-Listen umformuliert. Die Spec wird hier **nicht** editiert.

**Goal:** Fünf Hygiene-Befunde des Frameworks beseitigen, ohne neuen öffentlichen Contract:
(#1441) 0 `active-set.dangling-mention*` in `--check` und ein Guard, der inaktive
Rollen-Nennungen in aktiven Templates dauerhaft verhindert; (#1442) fünf geteilte
Routing-Token auf je genau einen aktiven Eigentümer schärfen, sprachneutral; (#1443) Issue
mit Messbegründung schließen, kein Code; (#1444) 11 unverifizierte Surfaces begründen und als
Build-Zeit-Warnung sichtbar machen (Warning-Zähler 5 → 8 nach #1441); (#1445) `consistency-check.py`
auf 0 Warnings bringen (Changelog-Scope + Schema-Wortlaut).

**Architecture:** Vier lokal begründete Eingriffe plus eine Issue-Schließung, in sechs
einzeln revertierbaren PRs. #1441 trennt **Semantik** (A1a: Detektor-Skip + Guard, ohne
Template-Änderung) von **Inhalt** (drei Batches, die je Template-, Golden-, Hash- und
Standalone-Fläche gemeinsam tragen) — das ist die kleinste Einheit, die grün ist.
#1442 ist ein reiner Datenvertrag (`config/role-defaults.yaml`) mit Render-Fan-out,
eingefrorenem Sprach-Ratchet und einem Rebaseline-Zyklus. #1444/#1445 sind
Detektor-Präzisionen ohne Render-Effekt. Provider-Unterschiede bleiben über
Capability-Daten (`config/provider-capabilities.yaml`) ausgedrückt, nie über
`if provider == …`.

**Tech Stack:** Python 3.9 (Stdlib + PyYAML nach ADR 0001), pytest, YAML/JSON-Config,
Markdown-Templates, `scripts/sync.py` (CLI), `scripts/rebaseline.py` (Rebaseline-Helper),
`scripts/consistency-check.py`.

**Spec:** docs/specs/2026-12-04-framework-hygiene-wave-spec.md

**Spec-ID (Trace-Anker):** `SPEC-framework-hygiene-wave-2026-12-04`

**Estimated effort:** `effort-estimator` (Textverweis, keine eigene Schätzung) — Welle XL,
weil sechs PRs mit sechs Merge-/CI-Zyklen und vier Rebaseline-Läufen (drei Template-Batches +
B) je PR. Der kritische Pfad ist die Rebaseline-/Gate-Kette A1b → A1c → A1d → B
(gemeinsame Hash-Artefakte) und die sequenzielle Merge-Disziplin, nicht die Code-Änderung.

**Assumptions:**
1. `python3 scripts/sync.py --check` ist auf `origin/main` Exit 0 mit `11 warning(s)` —
   sonst Baseline-Rotstelle (STOP, kein PR-Problem).
2. Jeder Template-Batch bringt **alle** von ihm abgeleiteten Flächen mit: sein
   `slimming-golden`-Golden, seine `standalone/agents/<role>.md`, die zwei `hashes.json`
   und die zwei Digest-Literale. Nur so ist er für sich grün (verifiziert:
   `orchestration-test.yml:130-157` + `test_standalone_export_in_sync.py:14-22`).
3. `scripts/rebaseline.py` schreibt beide `hashes.json`, alle `slimming-golden`-Goldens und
   alle `standalone/`-Exporte in **einem** Lauf; die zwei Digest-Literale bleiben Hand-Pins
   (Wert mit Modul-Helfer berechnen, nicht raten).
4. `standalone/agents/validator.md` driftet **nicht** (Diff liegt im
   `{{#if DOD_SECURITY_AUDIT}}`-Zweig, `_CONDITIONAL_FALSE_FLAGS`, `standalone.py:131,461`);
   `validator` hat außerdem kein `slimming-golden`-Golden (Corpus ohne Frontmatter).
   Deshalb kostet `validator` in Batch 3 nur eine Datei.
5. `tests/test_active_set_dangling.py` hostet die Detektor-Fixtures (AC-1441.4–.7) **und**
   den M5-Pin; `code-reviewer.md` und `tester.md` liegen beide in Batch 1, der Pin wird
   dort **einmal** umgestellt.
6. Kein Test pinnt `11 warning(s)`; geprüft: `grep -rn "11 warning" tests/` → nur unrelated
   `1 warning(s) found` (`test_config_unknown_keys.py:78`, `test_validate_config_only.py:66`).
7. Die drei `based-on`-Pins der 2-platform-Overrides bleiben unverändert (ADR-10, R11).

**Re-planning:** Nach jedem Merge prüfen: (a) hält Assumption 1 (Baseline grün, Zähler wie
erwartet)? (b) stimmen die Zeilenanker (V0 je PR)? (c) ist das Delta exakt die Batch-Liste?
(d) ist `--render-standalone --check` grün (der häufigste stille Rotpunkt)? Abweichung ⇒ STOP
statt Plan anpassen. `Umsetzungsstand` ist die führende Checkbox-Liste.

## Global Constraints

- **Scope geschlossen:** genau die Dateilisten aus Spec §„Dateilisten" — **47** Dateien für
  #1441, 18 für B, 8 für C. Rev. 2 verteilt die 47 nur anders (keine Datei kommt hinzu, keine
  fällt weg). Kein `conftest.py`, kein `VERSION`/`CHANGELOG.md`/`agent-meta-version`, keine
  `rules/**`, keine `snippets/**`, kein `se-component-requirements.md`, keine
  `agent-meta-*-expert`-Datei (ADR-9).
- **Sequenz strikt:** A1a → A1b → A1c → A1d → B → C, je PR neu von `main` nach dem Merge des
  Vorgängers. **Keine parallelen PRs** (gemeinsame Rebaseline-Artefakte:
  `generated-file-hashes.json`, `ac01-baseline/hashes.json`, `_FIXTURE_TREES`,
  `_GOLDEN_CORPUS_SHA256`, `standalone/`).
- **Jeder PR grün:** Pflicht-Gates je PR sind `sync.py --check`,
  `sync.py --render-standalone --check`, `sync.py --doctor`,
  `consistency-check.py --changed`, die gezielte pytest-Menge **und** die Vollsuite. Ein PR
  mit bewusst roten Pins ist **nicht** zulässig (das war der Defekt in Rev. 1).
- **TDD-Reihenfolge je Task:** Beobachtung/Test zuerst rot, dann implementieren, dann grün,
  dann Commit. Rot-Beleg im Task protokollieren; kein Task ist „grün angenommen".
- **Datei-Ownership:** `tests/test_active_set_dangling.py` wird von Task 3 (Detektor-Fixtures)
  und Task 7 (M5-Pin) berührt; `tests/test_no_role_routes_in_templates.py` von Task 4 (Guard)
  und Task 13 (Repo-weite Assertion). Beide Mehrfachberührungen sind über `Depends on:`
  strikt sequenziell. Alle übrigen Dateien je genau einmal je Phase.
- **Rebaseline nur per Tool:** `scripts/rebaseline.py` (steps `sync`/`ac01`/`standalone`/
  `topology`/`compact`/`digests`); Hand-Pins ausschließlich für `_GOLDEN_CORPUS_SHA256` und
  `_FIXTURE_TREES`. `.meta-config/rebaseline-log.jsonl` ist **kein** Commit-Artefakt.
- **Review-Checkpoints je PR:** `code-reviewer`-Loop **max 2 Iterationen** (danach STOP),
  `validator`-DoD-Check, Secret-Scan (`scripts/lib/secrets.py::scan_for_secrets` gegen den
  staged Diff) **vor jedem Commit**; ein Finding blockiert.
- **Commits:** Conventional Commits, Englisch, Imperativ, ≤ 72 Zeichen, kein BOM (Subject ab
  Byte 0), `git add` nur mit expliziten Pfaden.
- **Merge:** ausschließlich echter Merge-Commit (`gh pr merge --merge`), nur bei vollständig
  grüner CI; kein Squash, kein Rebase, kein Force. Push/Tag/Branch = `git`-Rolle.
- **#1443:** nur Issue-Kommentar + `closed as not planned`; **keine** Dateiänderung.
- **Spec unangetastet:** Rev. 1.4 bleibt wie freigegeben. Die Q1-Abweichung ist hier und im
  PR-Body von A1a dokumentiert; die Spec-Korrektur (Rev. 1.5) ist eine Folge-Aufgabe.

## Branch- und PR-Matrix

| Phase | Branch | Dateien | Issue-Ref im PR-Body | Commit-Typen |
|---|---|---|---|---|
| A1a | `fix/hygiene-1441-a1-2026-12-04` | 3 | `Refs #1441` | `fix(consistency)`, `test(templates)` |
| A1b | `fix/hygiene-1441-b1-2026-12-04` | 20 | `Refs #1441` | `fix(templates)`, `test(active-set)`, `chore:` |
| A1c | `fix/hygiene-1441-b2-2026-12-04` | 19 | `Refs #1441` | `fix(templates)`, `chore:` |
| A1d | `fix/hygiene-1441-b3-2026-12-04` | 15 | `Closes #1441` | `fix(templates)`, `test(templates)`, `chore:` |
| B | `fix/hygiene-1442-2026-12-04` | 18 | `Closes #1442` | `fix(routing)`, `test(routing)`, `chore:` |
| C | `fix/hygiene-1444-1445-2026-12-04` | 8 | `Closes #1444, #1445` | `fix(sync)`, `docs(config)`, `fix(consistency)`, `docs(schema)` |

Jeder Branch zweigt von `origin/main` **nach** dem Merge des Vorgängers
(`git fetch origin && git switch -c <branch> origin/main`).

## Batch-Zuordnung (bindend)

**Batch 1 (A1b) — 5 Templates mit den zwei Pin-Rollen:**
`code-reviewer` (21 Nennungen), `tester` (6), `agent-meta-manager` (6), `data-engineer` (6),
`api-specialist` (3) — 42 Nennungen.

**Batch 2 (A1c) — 5 Templates, je 3 Nennungen:**
`app-lifecycle-governor`, `concept-architect`, `concept-reviewer`, `dependency-auditor`,
`incident-responder` — 15 Nennungen.

**Batch 3 (A1d) — restliche 4:**
`log-analyzer` (3), `prompt-engineer` (3), `ui-ux-designer` (3), `validator` (1:
`validator.md:100`, plus `else`-Zweig) — 10 Nennungen.

Summe 42 + 15 + 10 = 67 = 66 Body-Nennungen (13 Templates) + 1 `validator.md`-Nennung.
`code-reviewer` und `tester` liegen bewusst in Batch 1, damit der
`test_active_set_dangling.py:56-59`-Pin genau einmal fällt.

## Gate-Matrix (je Phase)

| Phase | Kommandos | Erwartet |
|---|---|---|
| A1a | `--check`; `--render-standalone --check`; `--doctor`; `consistency-check.py --changed`; `pytest -q tests/test_active_set_dangling.py tests/test_active_set.py tests/test_no_role_routes_in_templates.py` | `--check` Exit 0, `dangling-mention-frontmatter` **0** (vorher 6), Gemini-Kommentar-INFOs **0** (vorher 6), Body-INFOs unverändert 66; Standalone Exit 0 (keine Template-Änderung); `--changed` 0 Errors |
| A1b | alle sechs Gates + Vollsuite | `--check` Exit 0; Body-INFOs nur noch aus Batch 2+3 (25); `--render-standalone --check` Exit 0; Delta exakt 20 Dateien; `ac01`/`_FIXTURE_TREES`/`_GOLDEN_CORPUS_SHA256` grün |
| A1c | dito | `--check` Exit 0; Body-INFOs nur noch aus Batch 3 (10); Delta exakt 19 |
| A1d | dito + `inactive_role_mentions(REPO_ROOT) == []` | `--check` Exit 0, `dangling-mention` **0** und `-frontmatter` **0** (AC-1441.1); Standalone Exit 0; Delta exakt 15 |
| B | `--check`; `--doctor`; `rebaseline.py --check-only`; AC-1442.9-Menge; Vollsuite | `routing.keyword-overlap` = 0 (AC-1442.1); kein `doctor.routing-keyword-overlap-active` (AC-1442.2); Delta exakt 18 (AC-1442.8) |
| C | `--check`; `--doctor`; `consistency-check.py`; `consistency-check.py --changed`; Vollsuite | `--check` `8 warning(s)` = 5 nach #1441 + 3 `surface-unverified` (AC-1444.5/.6); `--doctor` 11 `surface-unverified` (AC-1444.4); Consistency beide 0 Warnings (AC-1445.1) |
| Welle | AC-W.1-Kette + Vollsuite | alle Exit 0; AC-W.1/.2/.3 |

Die Vollsuite (`python -m pytest -q`) läuft in **jedem** Gate-Task, nicht nur am Wellenende:
die Datei-Teil Mengen der ACs haben R3-1 (`standalone/` unsichtbar für `--check`) verdeckt.

> **Gate-Korrektur (Spec Rev. 1.5, 2026-12-05):** Die C-Erwartung ist `8 warning(s)` (5 nach
> #1441 + 3 Surface-Warnungen), nicht 14 — die 6 `dangling-mention-frontmatter`-WARNINGS
> entfallen bereits mit #1441. `doctor.surface-unverified` bleibt 11.

## File Structure (Ownership)

```
Phase A1a (3)
  scripts/lib/consistency/active_set_refs.py   Modify  Provenance-Skip (T3)
  tests/test_active_set_dangling.py            Modify  Provenance-Fixtures (T3)
  tests/test_no_role_routes_in_templates.py    Modify  Guard T-INACTIVE-MENTION (T4)
Phase A1b (20)
  agents/1-generic/{code-reviewer,tester,agent-meta-manager,
    data-engineer,api-specialist}.md           Modify  Neutralisierung + Patch-Bump (T7)
  tests/fixtures/slimming-golden/<5 Stems>.md  Modify  Tool (T7)
  standalone/agents/<5 Stems>.md               Modify  Tool (T7)
  .meta-config/generated-file-hashes.json      Modify  Tool (T7)
  tests/fixtures/ac01-baseline/hashes.json     Modify  Tool (T7)
  tests/test_project_context_injection_render.py Modify _GOLDEN_CORPUS_SHA256 (T7)
  tests/test_opencode_v2_surface.py            Modify  _FIXTURE_TREES (T7)
  tests/test_active_set_dangling.py            Modify  M5-Pin (T7)
Phase A1c (19)
  agents/1-generic/{app-lifecycle-governor,concept-architect,
    concept-reviewer,dependency-auditor,incident-responder}.md Modify (T10)
  tests/fixtures/slimming-golden/<5 Stems>.md  Modify  Tool (T10)
  standalone/agents/<5 Stems>.md               Modify  Tool (T10)
  .meta-config/generated-file-hashes.json      Modify  Tool (T10)
  tests/fixtures/ac01-baseline/hashes.json     Modify  Tool (T10)
  tests/test_project_context_injection_render.py Modify _GOLDEN_CORPUS_SHA256 (T10)
  tests/test_opencode_v2_surface.py            Modify  _FIXTURE_TREES (T10)
Phase A1d (15)
  agents/1-generic/{log-analyzer,prompt-engineer,
    ui-ux-designer,validator}.md               Modify  (T13; validator: DOD-Zweig)
  tests/fixtures/slimming-golden/<3 Stems>.md  Modify  Tool (T13)
  standalone/agents/<3 Stems>.md               Modify  Tool (T13; validator unverändert)
  .meta-config/generated-file-hashes.json      Modify  Tool (T13)
  tests/fixtures/ac01-baseline/hashes.json     Modify  Tool (T13)
  tests/test_project_context_injection_render.py Modify _GOLDEN_CORPUS_SHA256 (T13)
  tests/test_opencode_v2_surface.py            Modify  _FIXTURE_TREES (T13)
  tests/test_no_role_routes_in_templates.py    Modify  Repo-Assertion (T13)
Phase B (18)
  config/role-defaults.yaml                    Modify  Keywords (T16)
  tests/test_routing_overlap.py                Modify  T16/T17
  tests/test_routing_keyword_overlap_check.py  Modify  len-9 -> len(KNOWN) (T17)
  tests/test_routing_keywords_language_neutral.py Modify Regression (T16)
  tests/routing-llm-eval/roles/{catalog,promptfooconfig}.generated.yaml Modify Generator (T18)
  tests/fixtures/slimming-golden/orchestrator.md           Modify Tool (T18)
  tests/fixtures/compact-golden/orchestrator.md            Modify Tool (T18)
  tests/fixtures/topology-golden/orchestrator.{declared-primary,declared-subagent,
    derived-primary.opencode,unset-derived-subagent.claude,
    unset-derived-subagent.gemini,unset-derived-subagent.opencode}.md Modify Tool (T18)
  .meta-config/generated-file-hashes.json      Modify  Tool (T18)
  tests/fixtures/ac01-baseline/hashes.json     Modify  Tool (T18)
  tests/test_project_context_injection_render.py Modify  _GOLDEN_CORPUS_SHA256 (T18)
  tests/test_opencode_v2_surface.py            Modify  _FIXTURE_TREES (T18)
Phase C (8)
  config/provider-capabilities.yaml            Modify  surface_rationale (T23)
  scripts/lib/consistency/context_budget.py    Modify  unverified_surfaces (T21)
  scripts/lib/sync_pipeline.py                 Modify  _surface_unverified_notice (T22)
  scripts/lib/consistency/crossrefs.py         Modify  _is_agent_or_command (T24)
  config/project-config.schema.json            Modify  temp-root description (T25)
  tests/test_surface_verified_signal.py        Create  T21/T22/T23
  tests/test_consistency_changelog_scope.py    Create  T24
  tests/test_consistency_temp_literals.py      Modify/Verify T25
```

## Übersicht

| # | Step | Agent | Depends on | Acceptance criteria |
|---|---|---|---|---|
| 1 | #1443 schließen (Kommentar + close, kein Code) | feedback | — | AC-1443.1, AC-1443.2 |
| 2 | A1a-V0: Baselines, 72/6-Zähler, Active-Set, Zeilenanker | developer | 1 | V0-Protokoll A1a |
| 3 | A1a: Provenance-Skip im Mention-Scan (zwei Formen) | developer | 2 | AC-1441.4/.5/.6/.7 |
| 4 | A1a: Guard `T-INACTIVE-MENTION` (nur Fixture-Tests) | developer | 3 | AC-1441.3 |
| 5 | A1a: Gates, Review, PR | tester | 4 | AC-1441.9 (Teilmenge); PR offen |
| 6 | A1b-V0: Versions-/Golden-/Standalone-Ausgangsstand | developer | 5 | V0-Protokoll A1b |
| 7 | A1b: Batch-1-Templates + Goldens + Standalone + Hashes + Pin | developer | 6 | AC-1441.8 (Batch), AC-1441.11 |
| 8 | A1b: Gates, Review, PR | developer | 7 | Delta 20; alle Gates grün |
| 9 | A1c-V0 + Batch 2 | developer | 8 | V0-Protokoll A1c |
| 10 | A1c: Batch-2-Templates + abgeleitete Flächen | developer | 9 | AC-1441.8 (Batch) |
| 11 | A1c: Gates, Review, PR | developer | 10 | Delta 19; alle Gates grün |
| 12 | A1d-V0 + Batch 3 | developer | 11 | V0-Protokoll A1d |
| 13 | A1d: Batch-3-Templates + Flächen + Repo-weite Guard-Assertion | developer | 12 | AC-1441.1/.2/.12/.13 |
| 14 | A1d: Gates, Review, PR | developer | 13 | Delta 15; `Closes #1441` |
| 15 | B-V0: `priority`=0, `len(findings)==9`, 8 Goldens, rc-a11y | developer | 14 | V0-Protokoll B |
| 16 | B: Keywords schärfen + Sprach-Regression | developer | 15 | AC-1442.3/.5 |
| 17 | B: Overlap-Pins auf `KNOWN_KEYWORD_OVERLAPS` (4) | developer | 16 | AC-1442.4/.7 |
| 18 | B: Eval-Korpus + Orchestrator-Goldens + Rebaseline | developer | 17 | AC-1442.6/.8 |
| 19 | B: Gates, Review, PR | developer | 18 | AC-1442.1/.2/.9 |
| 20 | C-V0: UNVERIFIED-Zellen, `11 warning(s)`-Pin-Suche | developer | 19 | V0-Protokoll C |
| 21 | C: `unverified_surfaces()` + Tests | developer | 20 | AC-1444.1 |
| 22 | C: `_surface_unverified_notice` + Emission | developer | 21 | AC-1444.2/.5/.6/.7 |
| 23 | C: `surface_rationale` (11 Einträge) + Rubric-Test | developer | 22 | AC-1444.3/.4 |
| 24 | C: Changelog-Scope auf Artefakt-Wurzeln | developer | 23 | AC-1445.2/.3 |
| 25 | C: Schema-Wortlaut auf `{{TMP_SINK_ABS_PATH}}` | developer | 24 | AC-1445.4/.5/.6 |
| 26 | C: Gates, Review, PR | developer | 25 | AC-1445.1/.7 |
| 27 | Wellen-Gate (AC-W.1/.2/.3) + Ledger-Abschluss | tester | 26 | AC-W.1/.2/.3 |

---

# Phase 0 — #1443 (kein PR)

### Task 1: #1443 als Messartefakt schließen

**Files:** keine (Issue-Kommentar + Close).
**Agent:** feedback
**Depends on:** —

**Interfaces:** Produces: Issue-Kommentar wortgleich zu Spec §„#1443 — Schließung" und
Status `closed as not planned`. Consumes: `python3 scripts/sync.py --doctor`-Ausgabe
(`variable-unreferenced` = 0, `doctor.dead-variable-code-quality-rules` = 1).

- [ ] Step 1: `python3 scripts/sync.py --doctor`; die zwei Zähler als AC-1443.2-Anker notieren.
- [ ] Step 2: `gh issue comment 1443 --body-file <Datei mit dem Spec-Wortlaut>`;
      `gh issue close 1443 --reason "not planned"`.
- [ ] Step 3: `rtk git status --porcelain` — erwartet unverändert.

**Akzeptanz:** AC-1443.1 (Wortlaut-Präsenz, keine Datei geändert), AC-1443.2 (Doctor-Zähler
unverändert). Kein Branch, kein Commit.

---

# Phase A1a — Detektor + Guard (3 Dateien)

### Task 2: A1a-V0 — Baselines, Zähler, Zeilenanker

**Files:** Read-only; Protokoll im PR-Body.
**Agent:** developer
**Depends on:** 1

**Interfaces:** Produces: V0-Protokoll A1a (Exitcodes, Ist-Zähler, Active-Set). Consumes:
`sync.py --check/--doctor`, `grep -n`.

- [ ] Step 1: `git rev-parse HEAD`; Abweichung zu `efe971e2`/`fa3c522e` als Drift notieren.
- [ ] Step 2: Sechs Gates als Baseline (inkl. `--render-standalone --check`) — alle Exit 0;
      Nicht-Null ⇒ STOP.
- [ ] Step 3: `grep -c "active-set.dangling-mention "` → 72;
      `grep -c "dangling-mention-frontmatter"` → 6;
      `grep -c "agent-meta-provenance" .gemini/agents/*-expert.md` → 6.
- [ ] Step 4: Active-Set: `validator` ∈ `roles`, `se-component-requirements` ∉ `roles`.

**Akzeptanz:** V0-Protokoll vollständig, keine Dateiänderung, kein Commit.

### Task 3: Provenance-Skip im Mention-Scan (Frontmatter-Block + Body-Kommentar)

**Files:** Modify `scripts/lib/consistency/active_set_refs.py`, Modify
`tests/test_active_set_dangling.py`.
**Agent:** developer
**Depends on:** 2

**Interfaces:** Produces: `_provenance_block(lines: list[str], key: str) -> set[int]`,
`_PROVENANCE_COMMENT_RE`, `_is_provenance_comment(line: str) -> bool`; `_collect`
(Signatur unverändert, `:273`) verwirft für `kind == "mention"` alle Treffer auf
Provenance-Zeilen. Consumes: `_line_hits` (`:244`) unverändert,
`config/active-set-references.yaml → provenance_keys:` (Default `("based-on","generated-from")`).

- [ ] Step 1: Tests (rot) in `tests/test_active_set_dangling.py`:
      `test_provenance_scalar_frontmatter_is_not_a_mention` (AC-1441.4),
      `test_provenance_block_scalar_and_list_are_not_mentions` (AC-1441.5),
      `test_gemini_provenance_comment_is_skipped_but_prose_is_not` (AC-1441.6: genau **ein**
      Body-Finding für die Prosa-Zeile), `test_provenance_block_and_body_mention_yield_one_body_finding`
      (AC-1441.7).
- [ ] Step 2: Rot-Beleg.
- [ ] Step 3: Implementieren (zeilenlokal für Kommentar, Key-Block für Frontmatter);
      `dispatch`-Pfad unberührt; `provenance_keys` fail-safe (fehlend/ungültig ⇒ Default).
- [ ] Step 4: `python -m pytest -q tests/test_active_set_dangling.py tests/test_active_set.py`
      — grün.
- [ ] Step 5: Secret-Scan; Commit `fix(consistency): skip provenance blocks and comments in
      the mention scan`.

**Akzeptanz:** AC-1441.4–.7 grün; Prosa-Zeile mit demselben Rollennamen bleibt eine Mention;
`_line_hits`/Token-Regex/`check_keyword_overlap` unverändert. **Keine Template-Änderung.**

### Task 4: Guard `T-INACTIVE-MENTION` (nur Fixture-Tests, noch keine Repo-Assertion)

**Files:** Modify `tests/test_no_role_routes_in_templates.py`.
**Agent:** developer
**Depends on:** 3

**Interfaces:** Produces: `active_render_files(repo_root=REPO_ROOT) -> list[Path]`,
`inactive_role_mentions(repo_root=REPO_ROOT) -> list[Finding]` (IC-1441-2); Allow-Reasons
`D-CONDITIONAL`, `D-PROVENANCE`, `D-BOUNDARY`, `D-REFERENCE`. Consumes:
`compute_active_set(cfg, agent_meta_root, project_root)` (`scripts/lib/active_set.py:103-109`),
`load_roles`, Helfer `conditional_block_roles:352`, `inline_conditional_spans:376`,
`marker_problems:317`.

- [ ] Step 1: Fixture-Tests (rot) für AC-1441.3: nackte Nennung → 1; positiver
      `{{#if ROLE_SECURITY_AUDITOR_ACTIVE}}` → 0; `{{else}}`-Zweig → 1; `**Not your job:**` →
      0; `based-on:` → 0; `<!-- agent-meta-provenance: -->` → 0; Gate-Test (Rolle in
      `project.yaml:roles:`, SE-Gate aus → kein Finding).
- [ ] Step 2: Rot-Beleg.
- [ ] Step 3: Implementieren mit `compute_active_set(...).roles` als einziger Scope-Quelle
      (inkl. `agent-meta-*.md`); Token-Regex `(?<![\w-])<rolle>(?![\w-])`, case-sensitiv.
      Fehlerpfad: fehlendes `roles:` ⇒ alle Rollen inaktiv ⇒ Test schlägt laut fehl.
- [ ] Step 4: `python -m pytest -q tests/test_no_role_routes_in_templates.py` — grün (die
      vorbestehenden Route-Guard-Tests bleiben grün, R4).
- [ ] Step 5: Secret-Scan; Commit `test(templates): guard inactive role mentions by
      active-set scope`.

**Akzeptanz:** AC-1441.3 grün. **Bewusst noch nicht** geprüft: die Repo-weite Assertion
(`inactive_role_mentions(REPO_ROOT) == []`) — sie wäre hier rot, weil die Templates noch 66
Nennungen tragen. Sie kommt in Task 13.

### Task 5: A1a-Gates, Review, PR

**Files:** Read-only; PR-Anlage.
**Agent:** tester (Gate), `code-reviewer`, `validator`
**Depends on:** 4

- [ ] Step 1: `python -m pytest -q tests/test_active_set_dangling.py tests/test_active_set.py
      tests/test_no_role_routes_in_templates.py tests/test_rebaseline_helper.py
      tests/test_standalone_export_in_sync.py` — grün.
- [ ] Step 2: `python3 scripts/sync.py --check` — Exit 0;
      `dangling-mention-frontmatter` = 0, Gemini-Kommentar-INFOs = 0, Body-INFOs 66 (unverändert).
- [ ] Step 3: `python3 scripts/sync.py --render-standalone --check` — Exit 0 (keine
      Template-Änderung); `python3 scripts/consistency-check.py --changed` — 0 Errors.
- [ ] Step 4: Vollsuite; Review-Loop; DoD; Secret-Scan.
- [ ] Step 5: Push + PR (`Refs #1441`) mit: Q1-Abweichung (4 statt 3 #1441-PRs, Grund
      Green-CI + 47 Dateien), Spec-Rev-1.5-Bedarf als Folge-Aufgabe, V0-Drift.

**Akzeptanz:** alle Gates grün; PR offen.

---

# Phase A1b — Template-Batch 1 (20 Dateien)

### Task 6: A1b-V0 — Ausgangsstand Batch 1

**Files:** Read-only.
**Agent:** developer
**Depends on:** 5 (A1a gemergt)

- [ ] Step 1: Baseline-Gates auf dem neuen `main` — Exit 0; sonst STOP.
- [ ] Step 2: `grep -n "version:"` der 5 Templates; `git hash-object` der 5 Goldens und der
      5 Standalone-Exporte; Ist-Werte der zwei Digest-Literale.
- [ ] Step 3: Bestätigen: alle 5 Rollen sind im Default-Matrix-Set (×9 Provider) und haben
      ein `slimming-golden`-Golden und einen `standalone/`-Export.

**Akzeptanz:** V0-Protokoll A1b. Kein Commit.

### Task 7: Batch 1 neutralisieren + alle abgeleiteten Flächen + Pin

**Files:** Modify die 5 `agents/1-generic/*.md` (Batch 1); Modify 5
`tests/fixtures/slimming-golden/*.md`, 5 `standalone/agents/*.md`,
`.meta-config/generated-file-hashes.json`, `tests/fixtures/ac01-baseline/hashes.json`,
`tests/test_project_context_injection_render.py`, `tests/test_opencode_v2_surface.py`,
`tests/test_active_set_dangling.py`.
**Agent:** developer
**Depends on:** 6

**Interfaces:** Produces: 5 Templates ohne ungedeckte Nennung, je Patch-Bump, plus die
zugehörigen Golden-/Hash-/Standalone-Flächen und den umgestellten M5-Pin. Consumes: Guard
aus Task 4 (Rot-Beleg), `scripts/rebaseline.py`.

- [ ] Step 1: Rot-Belege: `--check` zeigt die Batch-1-Nennungen (42); `--render-standalone
      --check` Exit ≠ 0 (5 stale Exporte); `pytest -q tests/test_template_slimming_equivalence.py`
      rot für die 5 Goldens.
- [ ] Step 2: Neutralisieren (Q2-Muster: neutrale Formulierung, wo der Rollenname nicht der
      Inhalt ist; `{{#if ROLE_<R>_ACTIVE}}` nur wo der Zweig eigenen Inhalt trägt).
- [ ] Step 3: Patch-Bump je Template (M4); `based-on`-Pins der 3 Overrides unverändert.
- [ ] Step 4: `python3 scripts/rebaseline.py --check-only --reason "#1441 batch 1"` — erwartet
      genau 5 Goldens + 5 Standalone + 2 `hashes.json`; jede andere Datei ⇒ STOP. Dann
      `--reason "#1441: neutralise batch 1 role mentions"`.
- [ ] Step 5: `_GOLDEN_CORPUS_SHA256` und `_FIXTURE_TREES` mit den Modul-Helfern neu setzen
      (nur die Literale).
- [ ] Step 6: Pin `tests/test_active_set_dangling.py:56-59` auf Mengengleichheit der zwei
      verbleibenden Paare (`release.md`↔`validator`, `developer.md`↔`validator`) umstellen —
      `code-reviewer.md`/`tester.md` verlieren ihre Nennung hier, deshalb **einmal** in
      diesem PR (AC-1441.11).
- [ ] Step 7: `rtk git status --porcelain` → exakt 20 Dateien; Secret-Scan.
- [ ] Step 8: Commits: `fix(templates): neutralise inactive role mentions in batch 1`,
      `test(active-set): repin dangling mention pairs after neutralisation`,
      `chore: rebaseline batch 1 renders, goldens and standalone exports`.

**Akzeptanz:** AC-1441.8 (nur die Batch-1-Fläche geändert), AC-1441.11; `--check` und
`--render-standalone --check` grün.

### Task 8: A1b-Gates, Review, PR

**Files:** Read-only; PR-Anlage.
**Agent:** developer
**Depends on:** 7

- [ ] Step 1: `--check` Exit 0; `grep dangling-mention` zeigt **nur** Batch-2/3-Rollen.
- [ ] Step 2: `--render-standalone --check` Exit 0; `--doctor` ohne neue Findings.
- [ ] Step 3: `pytest -q tests/test_ac01_render_identity.py
      tests/test_opencode_v2_surface.py tests/test_project_context_injection_render.py
      tests/test_active_set_dangling.py tests/test_standalone_export_in_sync.py` — grün.
- [ ] Step 4: Vollsuite; Review-Loop; DoD; Secret-Scan; Push + PR (`Refs #1441`), Delta 20.

**Akzeptanz:** alle Gates grün; Delta exakt 20 Dateien.

---

# Phase A1c — Template-Batch 2 (19 Dateien)

### Task 9: A1c-V0 — Ausgangsstand Batch 2

**Files:** Read-only.
**Agent:** developer
**Depends on:** 8 (A1b gemergt)

- [ ] Step 1: Baseline-Gates — Exit 0; sonst STOP.
- [ ] Step 2: Versions-/Golden-/Standalone-Ausgangsstand der 5 Rollen; Digest-Istwerte.
- [ ] Step 3: `--check`-Restzähler notieren (erwartet 25 Body-INFOs: Batch 2 = 15, Batch 3 = 10).

**Akzeptanz:** V0-Protokoll A1c. Kein Commit.

### Task 10: Batch 2 neutralisieren + abgeleitete Flächen

**Files:** Modify 5 `agents/1-generic/*.md`, 5 `slimming-golden`-Goldens, 5
`standalone/agents/*.md`, 2 `hashes.json`, `tests/test_project_context_injection_render.py`,
`tests/test_opencode_v2_surface.py`.
**Agent:** developer
**Depends on:** 9

**Interfaces:** Produces: 5 neutrale Templates + Patch-Bumps + Flächen; **kein** Pin-Update
(die Pin-Rollen liegen in Batch 1). Consumes: `scripts/rebaseline.py`.

- [ ] Step 1: Rot-Belege (`--check` 15 Nennungen; Standalone ≠ 0; Goldens rot).
- [ ] Step 2: Neutralisieren + Patch-Bumps (Q2/M4).
- [ ] Step 3: `rebaseline.py --check-only` → exakt 19 Dateien; dann schreiben.
- [ ] Step 4: Zwei Digest-Literale neu setzen.
- [ ] Step 5: `rtk git status --porcelain` → 19; Secret-Scan; Commits
      `fix(templates): neutralise inactive role mentions in batch 2`,
      `chore: rebaseline batch 2 renders, goldens and standalone exports`.

**Akzeptanz:** AC-1441.8 (Batch 2); `--check`/Standalone grün; `test_active_set_dangling.py`
unverändert grün (Pin bleibt gültig, da Batch 2 keine Pin-Rolle enthält).

### Task 11: A1c-Gates, Review, PR

**Files:** Read-only; PR-Anlage.
**Agent:** developer
**Depends on:** 10

- [ ] Step 1: `--check` Exit 0; Rest-INFOs = 10 (nur Batch 3).
- [ ] Step 2: `--render-standalone --check` Exit 0; `--doctor` unauffällig.
- [ ] Step 3: ac01/Opencode/Golden-/Standalone-Tests + Vollsuite; Review-Loop; DoD;
      Secret-Scan; Push + PR (`Refs #1441`), Delta 19.

**Akzeptanz:** alle Gates grün; Delta exakt 19.

---

# Phase A1d — Template-Batch 3 + Abschluss #1441 (15 Dateien)

### Task 12: A1d-V0 — Ausgangsstand Batch 3

**Files:** Read-only.
**Agent:** developer
**Depends on:** 11 (A1c gemergt)

- [ ] Step 1: Baseline-Gates — Exit 0; sonst STOP.
- [ ] Step 2: `--check` zeigt 10 Rest-Nennungen (log-analyzer 3, prompt-engineer 3,
      ui-ux-designer 3, validator 1).
- [ ] Step 3: `grep -n "security-auditor" agents/1-generic/validator.md` → `:100`;
      bestätigen, dass `standalone/agents/validator.md` und
      `slimming-golden/validator.md` **nicht** betroffen sind.

**Akzeptanz:** V0-Protokoll A1d. Kein Commit.

### Task 13: Batch 3 neutralisieren + Flächen + Repo-weite Guard-Assertion

**Files:** Modify 4 `agents/1-generic/*.md`, 3 `slimming-golden`-Goldens, 3
`standalone/agents/*.md`, 2 `hashes.json`, `tests/test_project_context_injection_render.py`,
`tests/test_opencode_v2_surface.py`, `tests/test_no_role_routes_in_templates.py`.
**Agent:** developer
**Depends on:** 12

**Interfaces:** Produces: letzte 4 neutrale Templates (inkl. `validator.md:100` exakt:
`{{#if DOD_SECURITY_AUDIT}}- Security audit: true — {{#if ROLE_SECURITY_AUDITOR_ACTIVE}}security-auditor{{else}}security audit{{/if}} mandatory{{/if}}`);
Repo-weite Assertion `inactive_role_mentions(REPO_ROOT) == []` (AC-1441.2). Consumes:
`scripts/rebaseline.py`, Guard aus Task 4.

- [ ] Step 1: Rot-Belege: `--check` 10 Nennungen; `--render-standalone --check` Exit ≠ 0
      für die 3 Rollen (AC-1441.12-Moment, **innerhalb** dieses PRs beobachtet und im selben
      PR geschlossen); Goldens rot.
- [ ] Step 2: Neutralisieren + Patch-Bumps; `validator.md:100` in der exakten Inline-Form
      (alle Marker auf einer Zeile, `marker_problems`-konform).
- [ ] Step 3: Rebaseline (`--check-only` → 15 Dateien; dann schreiben); 2 Digest-Literale
      neu setzen. `standalone/agents/validator.md` **muss** byte-identisch bleiben
      (AC-1441.13) — sonst STOP.
- [ ] Step 4: In `tests/test_no_role_routes_in_templates.py` die Repo-Assertion ergänzen
      (`test_repo_active_templates_have_no_inactive_mentions`): `inactive_role_mentions()
      == []` über `active_render_files()`; enthält `validator.md`, **nicht**
      `se-component-requirements.md` (AC-1441.2).
- [ ] Step 5: `rtk git status --porcelain` → 15; Secret-Scan; Commits
      `fix(templates): neutralise remaining inactive role mentions`,
      `test(templates): assert no inactive role mentions in the repo`,
      `chore: rebaseline remaining renders, goldens and standalone exports`.

**Akzeptanz:** AC-1441.1 (0/0 nach Rebaseline), AC-1441.2, AC-1441.12/.13 grün.

### Task 14: A1d-Gates, Review, PR (`Closes #1441`)

**Files:** Read-only; PR-Anlage.
**Agent:** developer
**Depends on:** 13

- [ ] Step 1: `python3 scripts/sync.py --check` — Exit 0; `dangling-mention` = 0 **und**
      `dangling-mention-frontmatter` = 0 (AC-1441.1); Warning-Zähler weiter 11.
- [ ] Step 2: `python3 scripts/sync.py --render-standalone --check` — Exit 0.
- [ ] Step 3: AC-1441.9-Menge wortgleich + `test_ac01_render_identity.py` +
      `test_opencode_v2_surface.py::test_fixture_tree_digests_consistent` — grün.
- [ ] Step 4: `consistency-check.py --changed` — 0 Errors (kein `version-bump`-Error, M4).
- [ ] Step 5: Vollsuite; Review-Loop; DoD; Secret-Scan; Push + PR mit `Closes #1441`,
      Delta 15, R11-Vermerk (`based-on`-Pins unverändert).

**Akzeptanz:** AC-1441.1/.9/.10 grün; #1441 wird geschlossen.

---

# Phase B — #1442 (18 Dateien)

### Task 15: B-V0 — Keywords, Pins, Goldens, Eval-Korpus

**Files:** Read-only.
**Agent:** developer
**Depends on:** 14 (A1d gemergt)

- [ ] Step 1: Baseline-Gates — Exit 0; `--check` zeigt 5 `routing.keyword-overlap`; sonst STOP.
- [ ] Step 2: `grep -n "priority" config/role-defaults.yaml` → 0;
      `grep -n "len(findings) == 9" tests/test_routing_keyword_overlap_check.py` → `:44`;
      `grep -l "ideation||" tests/fixtures | wc -l` → 8;
      `grep -c "rc-a11y" tests/routing-llm-eval/roles/catalog.generated.yaml`.
- [ ] Step 3: `pytest -q tests/test_routing_keywords_language_neutral.py` — grün
      (`PHASE0_ALLOW_MAX` = 17, `keyword_allow`-Länge 17).

**Akzeptanz:** V0-Protokoll B. Kein Commit.

### Task 16: Keywords schärfen + Sprach-Regression

**Files:** Modify `config/role-defaults.yaml`, `tests/test_routing_overlap.py`,
`tests/test_routing_keywords_language_neutral.py`.
**Agent:** developer
**Depends on:** 15

**Interfaces:** Produces (IC-1442-1, exakt):
`e2e-tester` → `E2E, End-to-End, Browser-Test, visuelle Regression, browser accessibility, browser a11y check`;
`ideation` → `Idee, Konzept, product vision, product idea`;
`developer` → `Bugfix, Implementierung, Code schreiben, small refactor`.
Unverändert: `accessibility-specialist`, `senior-developer`, `ui-ux-designer`,
`refactoring-specialist`. Consumes: `find_german_keywords` (`:36`), `KNOWN_KEYWORD_OVERLAPS`.

- [ ] Step 1: Tests (rot): Sprach-Regression für die drei geänderten Rollen; je Token
      (`a11y`, `accessibility`, `architektur`, `design`, `refactoring`) genau ein aktiver
      Eigentümer (AC-1442.3); `KNOWN_KEYWORD_OVERLAPS == {audit, post-mortem, schema, se leaf}`
      (AC-1442.4).
- [ ] Step 2: Rot-Beleg.
- [ ] Step 3: Drei Keyword-Strings ersetzen; **kein** `routing.priority`; `keyword_allow`/
      `PHASE0_ALLOW_MAX` unberührt; keine der drei verbotenen Komposita
      (`E2E-Accessibility-Check`, `Refactoring-Bedarf`, `Architektur-Recherche`).
- [ ] Step 4: Zielmenge (AC-1442.3/.4/.5) grün.
- [ ] Step 5: Secret-Scan; Commit `fix(routing): sharpen five ambiguous role keywords`.

**Akzeptanz:** AC-1442.3/.5 grün; AC-1442.4 vorbereitet.

### Task 17: Overlap-Pins auf `KNOWN_KEYWORD_OVERLAPS` (4) umstellen

**Files:** Modify `tests/test_routing_keyword_overlap_check.py`.
**Agent:** developer
**Depends on:** 16

**Interfaces:** Produces: `assert len(findings) == len(KNOWN_KEYWORD_OVERLAPS)` (4);
`test_all_roles_fixture_reports_all_nine_overlap_tokens` umbenannt
(`..._all_known_overlap_tokens`). Consumes: `pall`-Fixture (`all_gates=True`).

- [ ] Step 1: Rot-Beleg (`:36/:44` gegen die neue Map).
- [ ] Step 2: Assertion + Testname + Docstring ("9 Config-Token → 4 nach Schärfung",
      AC-1442.7).
- [ ] Step 3: `pytest -q tests/test_routing_keyword_overlap_check.py
      tests/test_routing_overlap.py` — grün.
- [ ] Step 4: Secret-Scan; Commit `test(routing): bind overlap pins to the known-overlap map`.

**Akzeptanz:** AC-1442.4/.7 grün.

### Task 18: Eval-Korpus + Orchestrator-Goldens + Rebaseline

**Files:** Modify `tests/routing-llm-eval/roles/{catalog,promptfooconfig}.generated.yaml`,
8 Orchestrator-Goldens, 2 `hashes.json`,
`tests/test_project_context_injection_render.py`, `tests/test_opencode_v2_surface.py`.
**Agent:** developer
**Depends on:** 17

**Interfaces:** Produces: regenerierter Rollen-Eval-Korpus
(`scripts/gen_role_routing_eval_catalog.py:86-102`) und neue Orchestrator-Goldens/hashes.
Consumes: `scripts/rebaseline.py`.

- [ ] Step 1: Rot-Belege (`test_role_routing_eval_catalog.py`, Golden-Tests).
- [ ] Step 2: Generator schreiben (`--write` bzw. dokumentierter `--check`-Modus).
- [ ] Step 3: `rebaseline.py --check-only` → exakt 18 Dateien; dann schreiben.
- [ ] Step 4: `_GOLDEN_CORPUS_SHA256` + `_FIXTURE_TREES` neu setzen.
- [ ] Step 5: `rtk git status --porcelain` → 18; `intents.yaml` **nicht** berührt (R12);
      Secret-Scan; Commit `chore: regenerate routing eval corpus and orchestrator goldens`.

**Akzeptanz:** AC-1442.6/.8 (Delta exakt 18); `intents.yaml` unverändert.

### Task 19: B-Gates, Review, PR

**Files:** Read-only; PR-Anlage.
**Agent:** developer
**Depends on:** 18

- [ ] Step 1: `--check` → 0 `routing.keyword-overlap` (AC-1442.1).
- [ ] Step 2: `--doctor` → kein `doctor.routing-keyword-overlap-active` (AC-1442.2).
- [ ] Step 3: AC-1442.9-Menge (5 Testdateien) — grün; `PHASE0_ALLOW_MAX` = 17.
- [ ] Step 4: Vollsuite; Review-Loop; DoD; Secret-Scan; Push + PR mit `Closes #1442`,
      R12-Vermerk, Delta 18.

**Akzeptanz:** AC-1442.1/.2/.8/.9 grün.

---

# Phase C — #1444 + #1445 (8 Dateien)

### Task 20: C-V0 — UNVERIFIED-Zellen, Zähler, Pin-Suche

**Files:** Read-only.
**Agent:** developer
**Depends on:** 19 (B gemergt)

- [ ] Step 1: Baseline-Gates — Exit 0, `--check` `11 warning(s)`; sonst STOP.
- [ ] Step 2: `grep -n "UNVERIFIED" config/provider-capabilities.yaml` → 11
      target-tragende Zellen (Claude 3, Gemini 4, Opencode 4); `--doctor` 11
      `surface-unverified`.
- [ ] Step 3: `grep -rn "surface-unverified" tests/` — Pin-Suche (am Arbeitsbaum: keiner).
- [ ] Step 4: `consistency-check.py` → genau 1 Warning (`temp-literal.sink-relative`,
      `config/project-config.schema.json:3278`); Allowlist `entries: []`.

**Akzeptanz:** V0-Protokoll C. Kein Commit.

### Task 21: `unverified_surfaces()` in `context_budget.py` + Tests

**Files:** Modify `scripts/lib/consistency/context_budget.py`; Create
`tests/test_surface_verified_signal.py`.
**Agent:** developer
**Depends on:** 20

**Interfaces:** Produces: `unverified_surfaces(caps: Mapping) -> list[str]` (IC-1444-1) —
sortiert, nur Surfaces mit `surface_target_key(name) is not None` **und**
`caps["surface_verified_state"][name] == "UNVERIFIED"`; Nicht-Mapping/fehlende Keys ⇒ `[]`.
Consumes: `_SURFACE_TARGET_KEYS` (`:501`), `surface_target_key` (`:509`).

- [ ] Step 1: Tests (rot): `test_unverified_surfaces_counts_eleven_pairs` (AC-1444.1:
      3/4/4, andere Provider 0), `test_unverified_surfaces_handles_missing_keys`.
- [ ] Step 2: Rot-Beleg (Funktion fehlt).
- [ ] Step 3: Implementieren; `_SURFACE_TARGET_KEYS` bleibt einzige Quelle.
- [ ] Step 4: `pytest -q tests/test_surface_verified_signal.py tests/test_context_budgets.py`
      — grün.
- [ ] Step 5: Secret-Scan; Commit `fix(sync): surface unverified provider surfaces at
      build time` (Teil 1/2, mit Task 22).

**Akzeptanz:** AC-1444.1 grün.

### Task 22: `_surface_unverified_notice` + Build-Zeit-Emission

**Files:** Modify `scripts/lib/sync_pipeline.py`; Modify
`tests/test_surface_verified_signal.py`.
**Agent:** developer
**Depends on:** 21

**Interfaces:** Produces: `_surface_unverified_notice(providers: Sequence[str],
capabilities: Mapping) -> list[str]` (IC-1444-2) — eine Zeile je Provider:
`surface-unverified: <Provider> <s1>, <s2> (generated artifacts may be ignored; see provider-capabilities.yaml surface_rationale)`;
Emission einmal pro Lauf im Bereich `sync_pipeline.py:1540-1555`, `log.warning(...)`, kein
`p0=True`. Consumes: `load_provider_capabilities(...)` (fail-safe `{}`),
`unverified_surfaces` (funktionslokal importiert).

- [ ] Step 1: Tests (rot): `test_notice_has_one_line_per_active_provider` (AC-1444.2: 3
      Zeilen, deterministisch); Pre-Fix-Rot AC-1444.5 (`grep -c` = 0).
- [ ] Step 2: Implementieren; leerer `providers`-Iterator ⇒ keine Warnung, kein Fehler;
      kein Render-/Hash-/Datei-Effekt.
- [ ] Step 3: `--check 2>&1 | grep -c "surface-unverified"` → 3; Summary `8 warning(s)`
      = 5 + 3 (AC-1444.6, Spec Rev. 1.5); `--doctor` bleibt 11.
- [ ] Step 4: `pytest -q tests/test_surface_verified_signal.py` — grün (AC-1444.7).
- [ ] Step 5: Secret-Scan; Commit `fix(sync): surface unverified provider surfaces at
      build time`.

**Akzeptanz:** AC-1444.2/.5/.6/.7 grün; die 11 bestehenden Warnungstypen einzeln unverändert.

### Task 23: `surface_rationale` (11 Einträge) + Rubric-Test

**Files:** Modify `config/provider-capabilities.yaml`; Modify
`tests/test_surface_verified_signal.py`.
**Agent:** developer
**Depends on:** 22

**Interfaces:** Produces: Geschwister-Key `surface_rationale:` je Provider, **nicht** unter
`surface_verified_state` verschachtelt; 11 Einträge (IC-1444-3). Consumes:
`doctor_predicates.py:238-263`, `doctor_registry.py:307-315` (String-Pfad bleibt gültig).

- [ ] Step 1: Test (rot) AC-1444.3: je target-tragender UNVERIFIED-Surface Länge ≥ 40,
      kein `TODO|TBD|FIXME`, Evidenz-Vokabular
      (`unverified|not verified|no runtime|missing evidence|source gap|probe|verify`).
- [ ] Step 2: 11 Begründungen (Rubric M6: wodurch unverifiziert + welcher Probe).
- [ ] Step 3: `pytest -q tests/test_surface_verified_signal.py tests/test_context_budgets.py`
      grün; `--doctor` weiterhin 11 `surface-unverified`.
- [ ] Step 4: Secret-Scan; Commit `docs(config): document per-surface verification
      rationale`.

**Akzeptanz:** AC-1444.3/.4 grün.

### Task 24: Changelog-Scope auf Artefakt-Wurzeln

**Files:** Modify `scripts/lib/consistency/crossrefs.py`; Create
`tests/test_consistency_changelog_scope.py`.
**Agent:** developer
**Depends on:** 23

**Interfaces:** Produces: `_is_agent_or_command(filepath: str) -> bool` (Signatur unverändert,
IC-1445-1) — `_ARTIFACT_ROOTS = ("agents/", "commands/")`, Basename mit führendem `.` ⇒
`False`. Consumes: `git diff --name-only --diff-filter=A` (POSIX, repo-relativ).

- [ ] Step 1: Tests (rot) AC-1445.3 (nur `agents/a.md`, `commands/b.md` True) und AC-1445.2
      (Scratch-Repo: `tests/fixtures/agents/x.md` ⇒ kein Finding; `agents/1-generic/x.md` ⇒
      ein Finding).
- [ ] Step 2: Rot-Beleg.
- [ ] Step 3: Implementieren; `check_changelog_mentions_new_files` unverändert.
- [ ] Step 4: `pytest -q tests/test_consistency_changelog_scope.py` — grün.
- [ ] Step 5: Secret-Scan; Commit `fix(consistency): scope the changelog check to artifact
      roots`.

**Akzeptanz:** AC-1445.2/.3 grün.

### Task 25: Schema-Wortlaut auf `{{TMP_SINK_ABS_PATH}}`

**Files:** Modify `config/project-config.schema.json` (`:3278`); Modify/Verify
`tests/test_consistency_temp_literals.py`.
**Agent:** developer
**Depends on:** 24

**Interfaces:** Produces: `temp-root`-`description` mit
`--basetemp {{TMP_SINK_ABS_PATH}}/<user>/pytest-agent-meta` (IC-1445-2). Consumes:
`temp_literals._BASETEMP_RE` (`:124`), `_is_relative_pin` (`:293`),
`SYSTEM_TEMP_LITERAL_RE` (`:88`), `_ABSOLUTE_VALUE_PREFIXES` (`:119`, enthält `{{`).

- [ ] Step 1: Test (rot) AC-1445.4 (beginnt mit `{{`, weder `--basetemp (` noch `/tmp/`) und
      AC-1445.5 (SHIP-Scan feuert weder `sink-relative` noch `system-temp`).
- [ ] Step 2: Nur den Beispielsatz ersetzen; **kein** `/tmp/…`; **kein** Allowlist-Eintrag
      (AC-1445.6).
- [ ] Step 3: `python3 scripts/consistency-check.py` → Exit 0, **0** Warnings (AC-1445.1).
- [ ] Step 4: Secret-Scan; Commit `docs(schema): use the sink placeholder for the pytest
      temp example`.

**Akzeptanz:** AC-1445.4/.5/.6 grün.

### Task 26: C-Gates, Review, PR

**Files:** Read-only; PR-Anlage.
**Agent:** developer
**Depends on:** 25

- [ ] Step 1: AC-1445.7-Menge — grün.
- [ ] Step 2: `--check` → `8 warning(s)` (5 + 3), 3 `surface-unverified`; `--doctor` → 11.
- [ ] Step 3: `consistency-check.py` und `--changed` → Exit 0, 0 Warnings/Errors.
- [ ] Step 4: Vollsuite; Review-Loop; DoD; Secret-Scan; Push + PR
      (`Closes #1444, #1445`), Delta 8.

**Akzeptanz:** AC-1444.4/.6, AC-1445.1/.7 grün.

---

# Wellen-Gate

### Task 27: AC-W.1/.2/.3 + Ledger-Abschluss

**Files:** Read-only; `Umsetzungsstand`-Update dieser Datei.
**Agent:** tester
**Depends on:** 26 (C gemergt)

- [ ] Step 1: AC-W.1-Kette wortgleich: `python3 scripts/sync.py --check &&
      python3 scripts/sync.py --render-standalone --check && python3 scripts/sync.py --doctor
      && python3 scripts/consistency-check.py && python3 scripts/consistency-check.py --changed`
      — Exit 0; `--check` 8 warning(s) (5 + 3), 0 `active-set.dangling-mention*`, 0
      `routing.keyword-overlap`; `--doctor` 11 `surface-unverified`, 1
      `doctor.dead-variable-code-quality-rules`.
- [ ] Step 2: AC-W.2-Zielmenge (12 Testdateien) — grün.
- [ ] Step 3: AC-W.3 `python -m pytest -q` — grün (Baseline-Rotstellen dokumentiert).
- [ ] Step 4: `Umsetzungsstand` auf `[x]`, Status `complete`.

**Akzeptanz:** AC-W.1/.2/.3 grün; Welle abgeschlossen.

---

## Sequenzierung und Barrieren

1. **#1443 (Task 1)** ist unabhängig und blockiert nichts (Q7 = sofort schließen).
2. **A1a vor A1b:** A1a ist semantisch (Detektor + Guard) und ändert **kein** Template —
   deshalb grün ohne Rebaseline. A1b verlässt sich auf den Guard für den Rot-Beleg.
3. **A1b → A1c → A1d:** jeder Batch ist eine **geschlossene** Einheit aus Templates +
   Goldens + Standalone + Hashes + Digest-Pins; genau deshalb darf keiner ohne den anderen
   gemergt werden. `standalone/` ist nicht separat lieferbar (der Sync-Test gated jeden PR).
4. **A1d → B:** gemeinsame Rebaseline-Flächen (`generated-file-hashes.json`,
   `ac01-baseline/hashes.json`, `_FIXTURE_TREES`, `_GOLDEN_CORPUS_SHA256`). Ein paralleler
   Schnitt kollidiert beim zweiten Merge.
5. **B → C:** C ist inhaltlich unabhängig, läuft aber sequenziell (Spec §Fix-Topologie).
   Kein paralleler PR in keiner Phase.
6. **Innerhalb A1b:** Templates → Rebaseline → Digest-Pins → Pin-Update, weil der Pin erst
   nach der Neutralisierung von `code-reviewer`/`tester` fallen darf.

## PR-/CI-/Merge-Checkliste (je Phase, im Gate-Task)

1. `rtk git status --porcelain` — nur die Dateien der Phase, keine Render-/Log-Artefakte.
2. Secret-Scan (`scripts/lib/secrets.py::scan_for_secrets`) gegen den staged Diff; Finding
   ⇒ STOP.
3. Push: `git push -u origin <branch>`.
4. PR: `gh pr create --base main --head <branch> --title "<Typ>: <Titel>" --body-file …`;
   Body enthält: Zusammenfassung, `**Spec:** docs/specs/2026-12-04-framework-hygiene-wave-spec.md`,
   Plan-Pfad, Delta-Dateiliste, abgehakte ACs, Issue-Ref, V0-Drift; bei A1a zusätzlich die
   Q1-Abweichung und den Spec-Rev-1.5-Bedarf.
5. CI abwarten (`gh pr checks --watch`); **rot ⇒ genau ein Fix-Versuch**, danach STOP.
6. Merge als echter Merge-Commit: `gh pr merge --merge` (kein `--squash`/`--rebase`/Force).
7. `main` grün verifizieren (`gh run list --branch main --limit 1`).
8. Nächsten Branch von `origin/main` neu ziehen (`git fetch origin && git switch -c …`).

## Risiken / Abbruch-Trigger

| Trigger | Aktion |
|---|---|
| Baseline-Gate in einem V0-Task nicht Exit 0 | STOP, Baseline-Rotstelle melden |
| Rebaseline-Diff enthält eine Datei außerhalb der Phasen-Liste | STOP, Drift melden; **nicht** per `--expect` freischalten |
| `--render-standalone --check` nach dem Batch rot | STOP — Batch unvollständig (häufigster Fehler) |
| Architektur-/Contract-Änderung nötig (neuer Resolver, Schema-Feld) | STOP, zurück an Spec-Owner |
| CI nach **einem** Fix-Versuch rot | STOP, Fehlerbild + Logs melden |
| `--check`-Zähler weicht von der Gate-Matrix ab | STOP, Ursache klären |
| Review-Loop > 2 Iterationen | STOP, Blocker an Orchestrator |
| Secret-Scan-Finding | Commit blockiert, manuelle Klärung |
| Unerwartete Render-Drift außerhalb der Batch-Rollen | STOP (R1/R2) |

Bekannte, akzeptierte Restpunkte: R6 (kein Repo-Bump), R10
(`doctor.dead-variable-code-quality-rules` bleibt WARNING), R11 (`based-on`-Pins unverändert,
im A1d-PR-Body benannt), R12 (`intents.yaml` Out-of-Scope, im B-PR-Body benannt).

## Spec-Drift (V0-Vorabprüfung am Arbeitsbaum `fa3c522e`)

Die Spec basiert auf `efe971e2`; folgende Anker wurden inhaltlich gegengeprüft (je V0-Task
erneut prüfen):

| Referenz | Befund |
|---|---|
| `active_set_refs.py` | `_collect:273`, `_line_hits:244`, `check_dangling_mention_frontmatter:351` |
| `test_active_set_dangling.py:56-59` | Subset-Pin mit den vier Paaren exakt wie in der Spec |
| `test_no_role_routes_in_templates.py` | `marker_problems:317`, `conditional_block_roles:352`, `inline_conditional_spans:376`, `D-BOUNDARY:424`, `D-REFERENCE:426` |
| `temp_literals.py` | `SYSTEM_TEMP_LITERAL_RE:88`, `_ABSOLUTE_VALUE_PREFIXES:119`, `_BASETEMP_RE:124`, `_is_relative_pin:293` |
| `context_budget.py` | `_SURFACE_TARGET_KEYS:501`, `surface_target_key:509`; `unverified_surfaces` fehlt |
| `provider-capabilities.yaml` | `surface_verified_state` bei `:193`, `:276`, `:360` (11 Zellen) |
| `test_routing_keyword_overlap_check.py` | `len(findings) == 9` auf `:44`, Testname `:36` |
| `test_routing_keywords_language_neutral.py` | `PHASE0_ALLOW_MAX = 17` (`:23`) |
| `sync_pipeline.py` | run-level Warnungen `:1549-1554`; `_surface_unverified_notice` fehlt |
| **CI-Gating (neu, Rev. 2)** | `orchestration-test.yml:130-133` (`test_ac01_render_identity` in HEAVY_SHARD_1), `:154-157` (`on: pull_request`, kein `paths:`), `:392-394` (Remainder-Shards); `test_standalone_export_in_sync.py:14-22` assertiert rc 0 |
| Goldens/Standalone | 8 Orchestrator-Goldens, 13 `slimming-golden`-Stems + `validator.md`, alle 13 Standalone-Exporte vorhanden |
| Neue Tests | `test_surface_verified_signal.py`, `test_consistency_changelog_scope.py` fehlen (Create) |
| `11 warning(s)`-Pin | kein Test pinnt die Zahl |

## Self-Review

- **AC-Abdeckung (41 ACs):** #1441 — .1→T13/T14 (A1d), .2→T13, .3→T4, .4/.5/.6/.7→T3,
  .8→T7/T10/T13 (je Batch), .9→T5/T8/T11/T14, .10→T7/T14, .11→T7, .12→T13 (pre-fix rot
  und im selben PR grün), .13→T13. #1442 — .1/.2→T19, .3/.5→T16, .4→T16/T17, .6→T18,
  .7→T17, .8→T18/T19, .9→T19. #1443 — .1/.2→T1 (+T27). #1444 — .1→T21, .2→T22, .3→T23,
  .4→T23/T27, .5→T22, .6→T22/T26, .7→T22. #1445 — .1/.7→T26, .2/.3→T24, .4/.5/.6→T25.
  AC-W.1/.2/.3→T27.
- **Rollen:** T2–T4, T6–T7, T8–T14, T15–T19, T20–T26 `developer`; T5/T27 `tester`; T1
  `feedback`. Kein Task ohne Agent.
- **Ownership:** 47 (#1441) + 18 (B) + 8 (C) = 73 Dateien, jede genau einer Phase zugeordnet.
  Zwei Mehrfachberührungen (`test_active_set_dangling.py`: T3/T7; 
  `test_no_role_routes_in_templates.py`: T4/T13) sind sequenziell, nie parallel.
- **Jeder PR grün:** kein Task verlässt sich auf „Rebaseline im Folge-PR"; jede der drei
  Template-Phasen trägt Golden, Standalone, beide `hashes.json` und beide Digest-Pins.
- **Interfaces:** jeder Task nennt Produces/Consumes mit Datei, Symbol, Signatur.
- **Rot-Belege:** T3/T4/T7/T10/T13/T16/T17/T18/T21/T22/T23/T24/T25 je mit beobachtetem
  Fehlschlag; kein Task ist „grün angenommen".
- **Keine Platzhalter:** jede Datei, jedes Symbol, jede Commit-Message ausgeschrieben.
- **`pipeline_stages`:** `implement: 3` ist **int** (`pipelines.parse_plan_ref` castet `int(v)`)
  und verweist auf Task 3 (`developer`).
- **Traceability:** `**Spec:**`-Pfad + `spec-id: SPEC-framework-hygiene-wave-2026-12-04`;
  Issue → Phase → Task → AC → Gate durchgängig; Q1-Abweichung dokumentiert.

## Umsetzungsstand

Wird je PR fortgeschrieben (führend; Status im Frontmatter nachziehen).

- [ ] **#1443** — Issue geschlossen, kein Code (T1) · AC-1443.1/.2
- [ ] **PR A1a** — `fix/hygiene-1441-a1-2026-12-04`, 3 Dateien (T2–T5)
  - [ ] T2 V0 A1a
  - [ ] T3 Detektor-Skip (AC-1441.4–.7)
  - [ ] T4 Guard, Fixture-Tests (AC-1441.3)
  - [ ] T5 Gates + PR `Refs #1441`
- [ ] **PR A1b** — `fix/hygiene-1441-b1-2026-12-04`, 20 Dateien (T6–T8)
  - [ ] T6 V0 A1b
  - [ ] T7 Batch 1: 5 Templates + Goldens + Standalone + Hashes + Pin (AC-1441.8/.11)
  - [ ] T8 Gates + PR `Refs #1441`
- [ ] **PR A1c** — `fix/hygiene-1441-b2-2026-12-04`, 19 Dateien (T9–T11)
  - [ ] T9 V0 A1c
  - [ ] T10 Batch 2 (AC-1441.8)
  - [ ] T11 Gates + PR `Refs #1441`
- [ ] **PR A1d** — `fix/hygiene-1441-b3-2026-12-04`, 15 Dateien (T12–T14)
  - [ ] T12 V0 A1d
  - [ ] T13 Batch 3 + Repo-Assertion (AC-1441.1/.2/.12/.13)
  - [ ] T14 Gates + PR `Closes #1441`
- [ ] **PR B** — `fix/hygiene-1442-2026-12-04`, 18 Dateien (T15–T19)
  - [ ] T15 V0 B
  - [ ] T16 Keywords + Sprach-Regression (AC-1442.3/.5)
  - [ ] T17 Overlap-Pins (AC-1442.4/.7)
  - [ ] T18 Korpus + Goldens + Rebaseline (AC-1442.6/.8)
  - [ ] T19 Gates + PR `Closes #1442` (AC-1442.1/.2/.9)
- [ ] **PR C** — `fix/hygiene-1444-1445-2026-12-04`, 8 Dateien (T20–T26)
  - [ ] T20 V0 C
  - [ ] T21 `unverified_surfaces()` (AC-1444.1)
  - [ ] T22 Build-Zeit-Signal (AC-1444.2/.5/.6/.7)
  - [ ] T23 `surface_rationale` (AC-1444.3/.4)
  - [ ] T24 Changelog-Scope (AC-1445.2/.3)
  - [ ] T25 Schema-Wortlaut (AC-1445.4/.5/.6)
  - [ ] T26 Gates + PR `Closes #1444, #1445`
- [ ] **Wellen-Gate** — AC-W.1/.2/.3 (T27); Status → `complete`
- [ ] **Folge-Aufgabe (nicht Teil der Welle)** — Spec Rev. 1.5: Dateilisten
      A1/A2a/A2b → A1a/A1b/A1c/A1d, AC-1441.1-Tag, AC-1441.8/.12/.13

## Trace

| Feld | Wert |
|---|---|
| Spec | docs/specs/2026-12-04-framework-hygiene-wave-spec.md (Rev. 1.4, APPROVED; Rev. 1.5 offen) |
| Spec-ID | `SPEC-framework-hygiene-wave-2026-12-04` |
| Plan | docs/plans/2026-12-04-framework-hygiene-wave-plan.md (Rev. 2) |
| Basis | `fa3c522e` (`origin/main`); Spec-Baseline `efe971e2` |
| Issues → Phasen | #1443→T1; #1441→A1a/A1b/A1c/A1d; #1442→B; #1444+#1445→C |
| PRs | 6 (A1a, A1b, A1c, A1d, B, C) — Q1-Abweichung: 4 statt 3 PRs für #1441 |
| Dateien | 73 unique (47 + 18 + 8); Σ PR-Dateien 83 wegen 3× gemeinsamer Hash-/Pin-Dateien |
| Kein Bump | `VERSION`, `.meta-config/project.yaml:agent-meta-version`, `CHANGELOG.md` |
