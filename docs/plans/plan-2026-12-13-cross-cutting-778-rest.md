# Cross-Cutting-Findings #778 — Rest-Scope (F-2/F-3/F-4/F-5) Implementation Plan

> Status: APPROVED (2026-12-15) — Freigabe durch den User (Mandat 2026-12-15); Spec APPROVED (2026-12-15)
> Scheiben-Status: S1 complete (2026-12-15) · S2 complete (2026-12-15) · S3 complete (2026-12-15; Q3: 1 Datei / 1 Block agents/2-platform/homeassistant-documenter.md:258; Welle 2c: 12 Templates / 53 Pfeile; Goldens: 29 Rollen) · S4 complete (2026-12-15) · S5 complete (2026-12-15)
> Rev.: 1 (2026-12-13) · Issue: #778 · Klassifikation: **XL (Architectural)** =
> fünf PR-Scheiben (S1 L, S2 M, S3 XL in 2 Wellen à L + Guard/Rebaseline, S4 S, S5 S)
> Basis: `agent-meta` `v2.0.0-beta.17`; Arbeitsbaum-Stand 2026-12-13. Alle Datei-Mengen dieses
> Plans wurden am Arbeitsbaum nachgemessen (grep/glob 2026-12-13); die Zählabweichungen zur
> Spec stehen in „Offene Punkte O-2/O-3".
> **F-1 (Referenzstandard-Feld) und F-6 (`provider-expert`/`intern-developer`) sind bereits
> umgesetzt und ausdrücklich NICHT Teil dieses Plans** (Spec §„Nicht-Ziele", Konzept §2:
> F-1 „umgesetzt", F-6 „verwerfen"). Kein Task fasst sie an — weder inhaltlich noch als
> Nebeneffekt einer Rebaseline (Byte-Gleichheit ist Prüfpunkt).
> Design-Basis (bindend, wird nicht neu bewertet): `docs/concepts/cross-cutting-findings-778.md`
> (APPROVED 2026-11-22).

**Goal:** Den abgespaltenen Rest von #778 in fünf Scheiben schließen — (F-2) Routing-Zeiger aus
allen Rollen-Templates entfernen und den bestehenden Guard ohne Schlupfloch schärfen, (F-3) die
Review-Fleet um vier Domänen-Indizes erweitern, das Regel-Schema vereinheitlichen und den
`AIS-`-Phantom-ID-Raum auflösen, (F-4) den MCP-/Tool-Bedarf je Item dokumentiert entscheiden,
(F-5) die Literatur-/Standard-Provenienz der zehn Review-/Audit-Rollen offenlegen.

**Architecture:** `config/role-defaults.yaml` (`routing`, `handoff.target_roles`) und
`agents/1-generic/orchestrator.md` bleiben die **einzige** Routing-Wahrheit; jedes Template trägt
höchstens **eine** byte-identische Zeigerzeile (`_CENTRAL_POINTER`, IC-2.5) und behält seine
Negativ-Selbstbeschränkungen. Die Review-Wahrheit liegt in `config/review-rules/<domain>.yaml`
(zehn Dateien, je ein ID-Präfix, ein dokumentiertes Schema, `standard_ref` als D2-Liste); die
vier neuen Domänen werden über `<rules-index>`-Blöcke in den Rollen zitiert, nie dupliziert.
Der Routing-Guard bleibt **single source** als Test (`tests/test_no_role_routes_in_templates.py`);
es entsteht **kein** zweites Guard-Modul unter `scripts/`. F-4 und F-5 sind reine
Doku-Deliverables unter `docs/analysis/` ohne Code-, Schema- oder Registry-Änderung.

**Tech Stack:** Markdown + YAML (Template-, Regel- und Doku-Text), JSON-Schema (stdlib-validiert),
pytest (bestehende Suite), `scripts/sync.py` (dry-run/validate), `scripts/rebaseline.py`,
`scripts/consistency-check.py`, `scripts/doc-index-check.py`.

**Spec:** `docs/specs/2026-12-13-cross-cutting-findings-778-spec.md` —
`spec-id: SPEC-cross-cutting-778-rest`

## Ausführungs-Gate (bindend, vor jedem Task)

- **Gate 1 — Spec- und Plan-Approval:** **erfüllt (2026-12-15).** Spec und Plan stehen auf `Status: APPROVED (2026-12-15)` (User-Freigabe).
- **Gate 2 — D-778-1 ist aufgelöst:** Der Folgeplan liegt unter `{{ARTIFACT_PLANS_DIR}}`
  (= `docs/plans/`) als `plan-2026-12-13-cross-cutting-778-rest.md` und referenziert
  `spec-id: SPEC-cross-cutting-778-rest`. Die Frage „Phase-H-Folgeplan vs. Loop-Rubrik" wird
  **nicht erneut diskutiert** (Spec D-778-1, 1510-Spec AC-6/IC-5). Konsequenz: **kein** Artefakt
  unter `docs/superpowers/plans`, **keine** Seite unter `knowledge/wiki/plans/`.
- **Gate 3 — Kein Doppelaufwand:** F-1 und F-6 sind erledigt und bleiben byte-gleich
  (`REFERENCE_STANDARDS_FIELD`, `check_reference_standards`, D2-Grammatik,
  `provider-expert`/`intern-developer`-Einträge). Kein Task berührt diese Bereiche; AC-14/AC-16
  prüfen die Unversehrtheit als Negativ-Assert.

## Global Constraints

- **Kein neues Python-Modul unter `scripts/`** (D2): der Routing-Guard bleibt ausschließlich
  `tests/test_no_role_routes_in_templates.py`; `config/active-set-references.yaml` bleibt
  unverändert (`delegate to` wird **nicht** in `dispatch_phrases` aufgenommen).
- **Kein neues Schema-Feld**, kein neuer Platzhalter: `config/role-defaults.yaml` erhält genau
  einen Kopfkommentar (IC-8); `config/project-config.schema.json`, `config/skills-registry.yaml`
  und `platform-configs/**` bleiben unangetastet.
- **Geschützt, byte-gleich:** `agents/1-generic/orchestrator.md`, alle `routing`-Blöcke und
  `handoff.target_roles`-Werte in `config/role-defaults.yaml`, die Rollen-Menge (kein neuer,
  kein entfernter Agent), F-1- und F-6-Code-Pfade.
- **Guard-Disziplin:** `ROUTE_RATCHET` bleibt **leer** (`:180`); `D-CONDITIONAL`,
  `D-ORCHESTRATOR`, `D-NONROLE`, `D-PIPELINE`, `D-ESCALATION` bleiben erhalten — entfernt werden
  ausschließlich `D-REFERENCE`, das Label `reference only`, die Zeilen-Prefixe `**Boundary:**` /
  `**Scope:**` (als Pfeil-Freistellung) und die Pfeil-Freistellung unter `**Not your job:**`.
- **Version-Bump:** jede geänderte Template-Datei erhöht `version` im Frontmatter
  (`scripts/lib/consistency/frontmatter.py:49-56`); `config/review-rules/*.yaml` behalten
  `version: 1` (kein Template-Vertrag).
- **Regeneration nur per Tool:** `tests/fixtures/ac01-baseline/hashes.json`,
  `tests/fixtures/slimming-golden/*`, `standalone/agents/*` und
  `.meta-config/generated-file-hashes.json` werden **ausschließlich** über
  `python3 scripts/rebaseline.py --reason "778 F-2 routing pointer consolidation"` erzeugt,
  nie hand-editiert (AC-16).
- **Pro Task:** ein Commit, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, ohne BOM;
  Tests grün (bzw. bei Red-Phase-Tasks: der beabsichtigte Rot-Beleg dokumentiert) vor dem Commit.
- Nach jeder Textänderung `python3 scripts/sync.py --dry-run` fehlerfrei; vor dem Commit
  `python3 scripts/sync.py --validate` rc 0.
- pytest mit `--basetemp=/var/tmp/agent-meta-pytest`.
- Ein Branch je Scheibe: `feat/cross-cutting-778-s1`, `-s2`, `-s3`, `-s4`, `-s5`
  (Branch-Guard); S3 committet Welle 1, Welle 2a und Welle 2b getrennt im **selben** PR.
- Keine Worktree-Isolation; alle Änderungen im Projektverzeichnis.
- Sprache: Plan-/Doku-Artefakte Deutsch, Code/Fixtures/Commits Englisch
  (`docs/specs/`, `docs/plans/`, `docs/analysis/`, `docs/concepts/` in Projektsprache).

## File Structure

**Zählung (gemessen 2026-12-13):** 70 hand-editierte Pfade (davon 8 neu angelegt) und 65
regenerierte Pfade — 135 benannte Dateien. Die Spec-Schätzung „≈ 81" zählt nur Quellebene (53
Templates + 19 Scheiben-Zeilen + Guard + `role-defaults` + 2 Baseline-JSONs); die 34
`standalone/`-Exporte und 29 Golden-Kopien sind hier zusätzlich einzeln enumeriert
(Reconciliation: Offene Punkte O-2).

### S1 — F-3a: vier Domänen-Indizes + vier Templates + Fleet-Test (9 Dateien, L)

- **Create** `config/review-rules/code.yaml` — Domäne `code`, Regeln `CR-01`–`CR-06` (IC-4) → AC-8
- **Create** `config/review-rules/concept.yaml` — Domäne `concept`, `CONCEPT-01`–`-07` (IC-4) → AC-8
- **Create** `config/review-rules/accessibility.yaml` — Domäne `accessibility`, `A11Y-01`–`-09`, WCAG-2.2-Delta (IC-4) → AC-8
- **Create** `config/review-rules/dependency.yaml` — Domäne `dependency`, `DEP-01`–`-06` (IC-4) → AC-8
- **Modify** `agents/1-generic/code-reviewer.md` — `<rules-index>` + Evidenzpflicht (IC-5), Version-Bump → AC-8
- **Modify** `agents/1-generic/concept-reviewer.md` — `<rules-index>` + Evidenzpflicht (IC-5), Version-Bump → AC-8
- **Modify** `agents/1-generic/accessibility-specialist.md` — `<rules-index>` + Evidenzpflicht (IC-5), Version-Bump → AC-8
- **Modify** `agents/1-generic/dependency-auditor.md` — `<rules-index>` + Evidenzpflicht (IC-5), Version-Bump → AC-8
- **Modify** `tests/test_review_fleet.py` — `RULES_DOMAIN_BY_ROLE` + zwei Domänen-Tests (IC-7.1) → AC-10

### S2 — F-3b: Schema + Normalisierung + ein ID-Raum (9 Dateien, M)

- **Create** `schemas/review-rules.schema.json` — Regel-Schema (IC-3), stdlib-validierbar → AC-7
- **Create** `tests/test_review_rules_index.py` — Schema-, Eindeutigkeits-, Präfix-, `standard_ref`-Tests (IC-7.2) → AC-7, AC-10
- **Modify** `config/review-rules/backend.yaml` — `standard_ref` als Liste, `BE-07` erhält `blocking`+`claim_type` (IC-3) → AC-7
- **Modify** `config/review-rules/database.yaml` — dito für `DB-07` → AC-7
- **Modify** `config/review-rules/frontend.yaml` — dito für `FE-07` → AC-7
- **Modify** `config/review-rules/security.yaml` — Semikolon-String `:17` in drei Listeneinträge (IC-3) → AC-7
- **Modify** `config/review-rules/ui.yaml` — D2-Eintrag `"WCAG@2.2#3.2.4"` bleibt Einzelelement (IC-3) → AC-7
- **Modify** `config/review-rules/ai.yaml` — `AI-01`–`AI-08` normalisieren + `AI-09`–`AI-14` anhängen (IC-6) → AC-7, AC-9
- **Modify** `agents/1-generic/ai-security-guardian.md` — Tabelle `:52-57` auf `AI-09`–`AI-14`, `:65`, `:71` (IC-6), Version-Bump → AC-9

### S3 — F-2: Routing-Zeiger entfernen + Guard schärfen (51 Templates + Guard + `role-defaults` + 65 regenerierte Pfade, XL = 2 Wellen à L)

**Welle 1 — 35 Dateien (34 Delegations-Blöcke + 1 Befund im Plattform-Override), Block → Zeigerzeile**

| # | Template | Sonderfall (IC-1) | Golden | Standalone-Export |
|---|---|---|---|---|
| 1 | `agents/1-generic/ai-observability-engineer.md` | Block → Zeigerzeile | — | ja |
| 2 | `agents/1-generic/release.md` | Block `:142` ist mehrzeilig | ja | ja |
| 3 | `agents/1-generic/database-reviewer.md` | dito | — | ja |
| 4 | `agents/1-generic/ai-security-guardian.md` | dito; zugleich S2 | — | ja |
| 5 | `agents/1-generic/incident-responder.md` | dito; zusätzlich Welle-2b-Zeilen `:94-95` | ja | ja |
| 6 | `agents/1-generic/e2e-tester.md` | dito | ja | ja |
| 7 | `agents/1-generic/frontend-component-engineer.md` | dito | ja | ja |
| 8 | `agents/1-generic/prompt-governor.md` | dito | — | ja |
| 9 | `agents/1-generic/refactoring-specialist.md` | dito | ja | ja |
| 10 | `agents/1-generic/ui-reviewer.md` | dito | — | ja |
| 11 | `agents/1-generic/ui-ux-designer.md` | dito | ja | ja |
| 12 | `agents/1-generic/documenter.md` | dito | ja | ja |
| 13 | `agents/1-generic/backend-reviewer.md` | dito | — | ja |
| 14 | `agents/1-generic/product-manager.md` | dito; zusätzlich Welle-2a-Zeile `:23` | ja | ja |
| 15 | `agents/1-generic/sre-engineer.md` | dito | — | ja |
| 16 | `agents/1-generic/code-reviewer.md` | dito; zugleich S1 | ja | ja |
| 17 | `agents/1-generic/technical-writer.md` | dito | ja | ja |
| 18 | `agents/1-generic/dependency-auditor.md` | dito; zugleich S1 | ja | ja |
| 19 | `agents/1-generic/llm-evaluator.md` | dito | — | ja |
| 20 | `agents/1-generic/proofreader.md` | dito (hand-off-Prosa im Block) | — | ja |
| 21 | `agents/1-generic/test-executor.md` | dito | ja | ja |
| 22 | `agents/1-generic/database-engineer.md` | dito | — | ja |
| 23 | `agents/1-generic/principal-developer.md` | dito („no higher tier"-Satz bleibt) | ja | ja |
| 24 | `agents/1-generic/design-system-architect.md` | dito | ja | ja |
| 25 | `agents/1-generic/frontend-reviewer.md` | dito | — | ja |
| 26 | `agents/1-generic/rag-engineer.md` | dito | — | ja |
| 27 | `agents/1-generic/tester.md` | dito; zusätzlich Welle-2a-Zeile `:97` | ja | ja |
| 28 | `agents/1-generic/accessibility-specialist.md` | dito; zugleich S1 | ja | ja |
| 29 | `agents/1-generic/app-lifecycle-governor.md` | dito (mit `D-CONDITIONAL`-Rollen) | ja | ja |
| 30 | `agents/1-generic/senior-developer.md` | dito (`D-ESCALATION`-Klausel im Block) | ja | ja |
| 31 | `agents/1-generic/security-auditor.md` | dito | — | ja |
| 32 | `agents/1-generic/data-engineer.md` | dito; zusätzlich Welle-2a-Zeile `:28` | ja | ja |
| 33 | `agents/1-generic/copyeditor.md` | dito | — | ja |
| 34 | `agents/1-generic/ai-governance-engineer.md` | dito | — | ja |
| 35 | `agents/2-platform/homeassistant-documenter.md` | `:258` Delegationsblock (Q3-Befund, gemessen) | — | — |

**Welle 2a — 12 Dateien (Boundary-/Section-Zeiger, repliziert in Welle 1 für 3 Überschneidungen)**

| # | Template | Sonderfall (IC-1-Sonderfall-Tabelle) |
|---|---|---|
| 36 | `agents/1-generic/requirements.md` | `:75` `## Boundary to` entfällt; Satz mit `{{ARTIFACT_PLANS_DIR}}/plan-` bleibt (AC-2) |
| 37 | `agents/1-generic/planner.md` | `:94` `## Boundary to` → `**Scope:**`-Satz ohne Rollenname (AC-3) |
| 38 | `agents/1-generic/se-validator.md` | `:29` `delegate to` → Negativform |
| 39 | `agents/1-generic/se-integration-and-test-manager.md` | `:20` `delegate to specialized V&V agents` → `coordinate the V&V work of the specialized roles below` |
| 40 | `agents/1-generic/validator.md` | `:105` `**Boundary:** code quality →` pfeilfrei |
| 41 | `agents/1-generic/tester.md` | `:97` `**Boundary:**` mit zwei Rollenzielen pfeilfrei (Welle-1-Datei) |
| 42 | `agents/1-generic/data-engineer.md` | `:28` `→ the database owner` pfeilfrei (Welle-1-Datei) |
| 43 | `agents/1-generic/product-manager.md` | `:23` `→ hand to` pfeilfrei (Welle-1-Datei) |
| 44 | `agents/1-generic/ux-researcher.md` | `:102-106` Arrow-Liste unter `## Boundaries (do not cover)` pfeilfrei |
| 45 | `agents/1-generic/privacy-compliance-officer.md` | `:104-109` dito |
| 46 | `agents/1-generic/feedback.md` | `:105` Conditional-Rollenzeiger → pfeilfreie Negativform |
| 47 | `agents/1-generic/meta-feedback.md` | `:107` dito |

**Welle 2b — 8 Dateien: Not-your-job-Pfeile, Tabellenzellen, Eskalationsliste**

| # | Template | Sonderfall (IC-1-Sonderfall-Tabelle) |
|---|---|---|
| 48 | `agents/1-generic/concept-specifier.md` | `:105` + `:133-136` `**Not your job:**` mit Rollen in Klammern, ohne Pfeil |
| 49 | `agents/1-generic/concept-reviewer.md` | `:138` + `:173-179` dito; zugleich S1 |
| 50 | `agents/1-generic/concept-architect.md` | `:107` + `:135-138` dito |
| 51 | `agents/1-generic/bug-feature-analyzer.md` | `:82`, `:84` Tabellenzellen ohne Rollenzeiger, Spalte bleibt |
| 52 | `agents/1-generic/incident-responder.md` | `:94-95` zwei Conditional-Rollenzeiger (Welle-1-Datei) |
| 53 | `agents/1-generic/ideation.md` | `:20` `hand off in a structured way` → `leave the output ready to be formalized` |
| 54 | `agents/1-generic/se-requirements.md` | `:108` `D-CONDITIONAL` bleibt; `{{else}}`-Zweig ohne Rollenname prüfen |
| 55 | `agents/1-generic/se-senior-developer.md` | `:151` Eskalationsliste `se-interface-mgr`/`se-architect` → pfeilfrei (nicht `D-ESCALATION`-gedeckt) |

**S3-Begleitdateien**

- **Modify** `tests/test_no_role_routes_in_templates.py` — Guard-Verschärfung (IC-2, Punkte 1–6) → AC-1, AC-4, AC-5, AC-6
- **Modify** `config/role-defaults.yaml` — ein Kopfkommentar nach `:6`, vor `roles:` (IC-8) → AC-11
- **Regenerate** `tests/fixtures/ac01-baseline/hashes.json` — AC-16
- **Regenerate** `.meta-config/generated-file-hashes.json` — AC-16
- **Regenerate** 29 Golden-Kopien: Welle 1 — `release`, `incident-responder`, `e2e-tester`, `frontend-component-engineer`, `refactoring-specialist`, `ui-ux-designer`, `documenter`, `product-manager`, `code-reviewer`, `technical-writer`, `dependency-auditor`, `test-executor`, `principal-developer`, `design-system-architect`, `tester`, `accessibility-specialist`, `app-lifecycle-governor`, `senior-developer`, `data-engineer`; Welle 2 — `requirements`, `planner`, `ideation`, `validator`, `concept-specifier`, `concept-reviewer`, `concept-architect`, `feedback`, `meta-feedback`, `bug-feature-analyzer` (alle unter `tests/fixtures/slimming-golden/`) → AC-16
- **Regenerate** 34 Exporte `standalone/agents/<rolle>.md` — genau die Wellen-1-Rollen aus der Tabelle oben → AC-16
- **Unverändert (Negativ-Assert):** `tests/fixtures/slimming-golden/intern-developer.md`,
  `tests/fixtures/slimming-golden/orchestrator.md` (F-6/Non-Goal)

### S4 — F-5: Provenienz-Artefakt (2 Dateien, S)

- **Create** `docs/analysis/analysis-2026-12-13-review-provenance-778.md` — 10-Zeilen-Tabelle (IC-10) → AC-13
- **Modify** `docs/INDEX.md` — eine Zeile unter `## analysis (38)`, Muster `:30-37` → AC-16

### S5 — F-4: MCP-/Tool-Bedarfsentscheidung (2 Dateien, S)

- **Create** `docs/analysis/analysis-2026-12-13-mcp-tool-needs-778.md` — vier Item-Entscheidungen (IC-9) → AC-12
- **Modify** `docs/INDEX.md` — eine `## analysis`-Zeile, zusätzlich die fehlende `## specs`-Zeile dieser Spec und die `## plans`-Zeile dieses Plans (Vorlage `:110-111`) → AC-12, AC-16

### Plan-Statuszeile

- **Modify** `docs/plans/plan-2026-12-13-cross-cutting-778-rest.md` — Statuszeile je Scheiben-Abschluss (S1-T5, S2-T4, S3-T6, S4-T4, S5-T4)

---
pipeline_stages:
  implement: 1
---

**Stage-Zuordnung:** Die Pipeline `feature-lifecycle` hat genau eine `plan-driven`-Stage,
`implement` (`config/role-defaults.yaml:2795-2805`, `allowed_agents`: `junior-developer`,
`developer`, `senior-developer`, `frontend-component-engineer`). Alle 23 Tasks laufen in dieser
einen Stage; `implement: 1` ist die Ordnungsnummer des ersten Tasks (`S1-T1`), die Tasks 2–23
folgen in der Reihenfolge der Scheiben und der `Depends on:`-Ketten. `branch`, `approve`,
`commit` sind eigene Stages und nicht plan-driven — sie stehen deshalb nicht im Block.

## Agent-Tier je Task

| Task | Umfang | Tier | Agent |
|---|---|---|---|
| S1-T1 | 2 neue Tests + Mapping-Dict im Fleet-Test | S | `junior-developer` |
| S1-T2 | 4 neue Regel-Dateien, 6/7/9/6 Regeln | M | `developer` |
| S1-T3 | 2 Templates: `<rules-index>` + Evidenzpflicht | M | `developer` |
| S1-T4 | 2 Templates: `<rules-index>` + Evidenzpflicht | M | `developer` |
| S1-T5 | Slice-Verifikation, Planstatus | S | `junior-developer` |
| S2-T1 | JSON-Schema + neues Testmodul (4 Tests) | M | `developer` |
| S2-T2 | fünf Bestandsdateien normalisieren | M | `developer` |
| S2-T3 | `ai.yaml` normalisieren + 6 Regeln anhängen, Guardian-Template | L | `senior-developer` |
| S2-T4 | Slice-Verifikation, Planstatus | S | `junior-developer` |
| S3-T1 | Guard-Flip A + 35 Templates mechanisch | L | `senior-developer` |
| S3-T2 | 12 Templates inhaltlich (Speech-Acts, Pins) | L | `senior-developer` |
| S3-T3 | Guard-Flip B + 8 Templates | L | `senior-developer` |
| S3-T4 | IC-8-Kommentar + Handoff-Vertragsprüfung | M | `developer` |
| S3-T5 | Rebaseline (65 generierte Pfade) | M | `developer` |
| S3-T6 | Slice-Verifikation, Planstatus | S | `junior-developer` |
| S4-T1 | Provenienz-Doc: Kopf + Quellklassen-Abschnitt | S | `junior-developer` |
| S4-T2 | Provenienz-Doc: 5 Rollenzeilen | M | `developer` |
| S4-T3 | Provenienz-Doc: 5 Rollenzeilen | M | `developer` |
| S4-T4 | Index-Zeile + Abschlussverifikation | S | `junior-developer` |
| S5-T1 | MCP-Doc: Kopf + Kontext | S | `junior-developer` |
| S5-T2 | MCP-Doc: 4-Zeilen-Item-Tabelle | M | `developer` |
| S5-T3 | MCP-Doc: Nicht-Entschieden + Trace | S | `junior-developer` |
| S5-T4 | Index-Zeilen (analysis/specs/plans) + Abschlussverifikation | S | `junior-developer` |

---

### Task S1-T1: Domänen-Indizes als Red-Phase pinnen

**Files:** Modify `tests/test_review_fleet.py`
**Interfaces:** IC-7.1. Produces: Modul-Konstante
`RULES_DOMAIN_BY_ROLE: dict[str,str] = {"code-reviewer": "code", "concept-reviewer": "concept",
"accessibility-specialist": "accessibility", "dependency-auditor": "dependency"}`; Test
`test_domain_rules_index_section()` (für jede der vier Rollen: `<rules-index>`-Block vorhanden,
Kopfzeile `## Rules index (P3)`, Datei `config/review-rules/<domain>.yaml` existiert über
`RULES_DIR`); Test `test_domain_rules_indexes_cite_ids_matching_templates()` (jede im Template
genannte ID aus `^(CR|CONCEPT|A11Y|DEP)-\d{2}$` existiert in der Datei derselben Domäne).
Consumes: `AGENTS`/`RULES_DIR` (`:11-12`), `FLEET_ROLES` (`:15-22`, bleibt bei 5 Rollen),
`_template()` (`:27-28`).
**Depends on:** Gate 1 · **Parallel:** —

- [ ] Step 1: `RULES_DOMAIN_BY_ROLE` als Modul-Konstante direkt nach `FLEET_ROLES` einfügen;
      `FLEET_ROLES` byte-gleich lassen (D5, AC-10).
- [ ] Step 2: `test_domain_rules_index_section()` schreiben — Blockgrenzen über
      `text.split("<rules-index>", 1)[1].split("</rules-index>", 1)[0]`, Existenz der YAML-Datei
      über `(RULES_DIR / f"{domain}.yaml").is_file()`.
- [ ] Step 3: `test_domain_rules_indexes_cite_ids_matching_templates()` schreiben — Regex
      `re.findall(r"^(CR|CONCEPT|A11Y|DEP)-\d{2}$", block, re.M)` gegen den Block, dann
      `yaml.safe_load` der Datei (`tests/test_review_fleet.py` nutzt bereits `yaml`, `:9`).
- [ ] Step 4: `python3 -m pytest tests/test_review_fleet.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → zwei neue Tests rot, die bestehenden acht grün (Red-Beleg).
- [ ] Step 5: Commit `test: pin domain rules indexes for four review roles`.

**Acceptance:** AC-10 (Testanteil), AC-8 (Red-Beleg für die vier Domänen).

### Task S1-T2: Vier Domänen-Regeldateien anlegen

**Files:** Create `config/review-rules/code.yaml`; Create `config/review-rules/concept.yaml`;
Create `config/review-rules/accessibility.yaml`; Create `config/review-rules/dependency.yaml`
**Interfaces:** IC-4. Produces: vier Dateien mit `version: 1`, `domain: <name>`, `rules:`-Liste;
Pflichtfelder je Regel `id`, `title`, `severity_hint`, `blocking`, `claim_type`, `standard_ref`
(Liste, leer = `[]`); ID-Räume `CR-01`–`CR-06` (Single Responsibility, DRY ≥ 2 Stellen, KISS/YAGNI,
Blast-Radius ohne Analyse, Claim ohne `file:line`, Rating ohne Worst-Case-Vorrang),
`CONCEPT-01`–`CONCEPT-07` (Vollständigkeit, Logiklücken, ungeprüfte Annahmen, fehlende
Alternativen, Risiken ohne Mitigation, Machbarkeit, Konsistenz Ziel↔Ansatz),
`A11Y-01`–`A11Y-06` = WCAG-2.2-Delta `2.5.8`/`2.5.7`/`2.4.11`/`3.2.6`/`3.3.7`/`3.3.8`,
`A11Y-07` Semantik/Keyboard/Fokus, `A11Y-08` Kontrast, `A11Y-09` ARIA-Praxis (APG),
`DEP-01`–`DEP-06` (bekannte CVE, Versions-Drift/EOL, Lizenzkonflikt, deprecated/archiviert,
transitive Lücke, fehlende Provenienz). Consumes: Kommentar-Header-Muster
`config/review-rules/frontend.yaml:1-7`; `standard_ref`-Form aus IC-3.
**Depends on:** S1-T1 · **Parallel:** —

- [ ] Step 1: `code.yaml` anlegen — `CR-01`–`CR-06`, mindestens eine Regel mit Standard
      (`ISO/IEC 25010`), übrige `standard_ref: []`.
- [ ] Step 2: `concept.yaml` anlegen — `CONCEPT-01`–`-07` gespiegelt aus den sieben Dimensionen
      `concept-reviewer.md:30-38`; `-01`/`-07` mit `ISO/IEC/IEEE 29148`.
- [ ] Step 3: `accessibility.yaml` anlegen — `A11Y-01`–`-06` je `"WCAG@2.2#<SC>"`, `-07`/`-08`
      mit WCAG-Bezug, `-09` `"WAI-ARIA@1.2"`.
- [ ] Step 4: `dependency.yaml` anlegen — `DEP-01`–`-06` gespiegelt aus
      `dependency-auditor.md:59-66`; `-01` `CWE-1104`, `-03` `SPDX (ISO/IEC 5962)`.
- [ ] Step 5: Keine Literatur-Recherche (Q2): jeder Regeltext leitet sich aus dem jeweiligen
      Rollen-Template ab; kein Standard, der dort nicht schon genannt ist.
- [ ] Step 6: `python3 -m pytest tests/test_review_fleet.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `test_domain_rules_index_section` grün für die Datei-Existenz; der ID-Abgleich bleibt rot
      bis S1-T3/S1-T4.
- [ ] Step 7: Commit `feat: add code, concept, accessibility and dependency rule indexes`.

**Acceptance:** AC-8 (Dateianteil), AC-7 (Feldschema vorab eingehalten).

### Task S1-T3: `<rules-index>` in `code-reviewer` und `concept-reviewer`

**Files:** Modify `agents/1-generic/code-reviewer.md`; Modify `agents/1-generic/concept-reviewer.md`
**Interfaces:** IC-5. Produces: je Template ein `<rules-index>`-Block direkt nach `</persona>` und
vor `<workflow>` in der Struktur von `frontend-reviewer.md:22-38`; Fallback-Tabelle nennt genau
die IDs aus S1-T2 (keine zusätzlichen, keine fehlenden); Finding-Schema mit `rule_id` und
`evidence(snippet)` analog `database-reviewer.md:51`. Consumes: ID-Listen aus S1-T2;
Fleet-Blockform `frontend-reviewer.md:22-38`.
**Depends on:** S1-T2 · **Parallel:** PG-S1-A (mit S1-T4)

- [ ] Step 1: In `code-reviewer.md` den `<rules-index>`-Block mit `CR-01`–`CR-06` einfügen;
      Ladesatz: „If `config/review-rules/code.yaml` exists → load it. Every finding MUST cite a
      `rule_id` from that index; findings citing unknown IDs are invalid."
- [ ] Step 2: Finding-Schema des Templates um `rule_id` und `evidence(snippet)` ergänzen;
      `RESULT`/`FINDINGS` strukturell unverändert, **kein** `MERGE_SCORE` (D5).
- [ ] Step 3: In `concept-reviewer.md` analog mit `CONCEPT-01`–`-07`; die sieben
      Bewertungs-Dimensionen (`:30-38`) bleiben inhaltlich unverändert.
- [ ] Step 4: In beiden Dateien `version` im Frontmatter erhöhen (Patch-Stelle).
- [ ] Step 5: `python3 -m pytest tests/test_review_fleet.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → `test_domain_rules_index_section`, `test_domain_rules_indexes_cite_ids_matching_templates`
      grün für beide Rollen; die fünf Fleet-Zusicherungen bleiben grün.
- [ ] Step 6: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit
      `docs: cite code and concept rule indexes from reviewer templates`.

**Acceptance:** AC-8 (zwei von vier Rollen), AC-15 (Version-Bump).

### Task S1-T4: `<rules-index>` in `accessibility-specialist` und `dependency-auditor`

**Files:** Modify `agents/1-generic/accessibility-specialist.md`;
Modify `agents/1-generic/dependency-auditor.md`
**Interfaces:** IC-5. Produces: `<rules-index>`-Block nach `</persona>`/vor `<workflow>`, Fallback
`A11Y-01`–`A11Y-09` bzw. `DEP-01`–`DEP-06`; Finding-Schema mit `rule_id` + `evidence(snippet)`.
Consumes: ID-Listen aus S1-T2; WCAG-Kriterien `accessibility-specialist.md:64-70`;
Kategorien `dependency-auditor.md:59-66`.
**Depends on:** S1-T2 · **Parallel:** PG-S1-A (mit S1-T3)

- [ ] Step 1: `accessibility-specialist.md` — Block mit `A11Y-01`–`A11Y-09` einfügen; die
      WCAG-2.2-Delta-Tabelle `:64-70` bleibt als Arbeitsgrundlage erhalten.
- [ ] Step 2: `dependency-auditor.md` — Block mit `DEP-01`–`DEP-06` einfügen; die bestehende
      Kategorienliste `:59-66` bleibt erhalten.
- [ ] Step 3: In beiden Dateien das Finding-Schema um `rule_id` + `evidence(snippet)` ergänzen;
      `RESULT`/`FINDINGS` unverändert, kein `MERGE_SCORE`.
- [ ] Step 4: In beiden Dateien `version` erhöhen.
- [ ] Step 5: `python3 -m pytest tests/test_review_fleet.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → Domänen-Tests grün für alle vier Rollen.
- [ ] Step 6: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit
      `docs: cite accessibility and dependency rule indexes from templates`.

**Acceptance:** AC-8 (vollständig), AC-15.

### Task S1-T5: Scheiben-Abschluss S1

**Files:** Modify `docs/plans/plan-2026-12-13-cross-cutting-778-rest.md`
**Interfaces:** Produces: Statuszeile `S1 complete` in diesem Plan; Consumes: S1-T1–S1-T4.
**Depends on:** S1-T3, S1-T4 · **Parallel:** —

- [ ] Step 1: `python3 -m pytest tests/test_review_fleet.py tests/test_contract_labels.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 2: `grep -Rn "MERGE_SCORE" agents/1-generic/{code-reviewer,concept-reviewer,accessibility-specialist,dependency-auditor}.md`
      → 0 Treffer (AC-8).
- [ ] Step 3: `python3 scripts/sync.py --validate` und
      `python3 scripts/consistency-check.py` → rc 0.
- [ ] Step 4: Plan-Statuszeile auf `S1 complete` setzen; Commit
      `docs: close plan slice s1 for cross-cutting findings 778`.

**Acceptance:** AC-8, AC-10, AC-15, AC-14 (Regressionslauf ohne Rollen-Änderung).

### Task S2-T1: Schema und Eindeutigkeits-Tests (Red-Phase)

**Files:** Create `schemas/review-rules.schema.json`; Create `tests/test_review_rules_index.py`
**Interfaces:** IC-7.2 + IC-3. Produces: JSON-Schema mit `required`
`["version","domain","rules"]`, je Regel `required`
`["id","title","severity_hint","blocking","claim_type","standard_ref"]`, `id`-Pattern
`^(AI|BE|DB|FE|SEC|UI|CR|CONCEPT|A11Y|DEP)-\d{2}$`, `standard_ref` als `array` von Strings,
`additionalProperties: false` für Regel-Objekte mit `source`/`asvs_level` als optional.
Testmodul mit `test_all_indexes_validate_against_schema()` (stdlib-Validator, kein
`jsonschema`-Import), `test_rule_ids_are_globally_unique()`, `test_one_prefix_per_file()`,
`test_standard_ref_is_list_in_d2_grammar()` (nutzt
`scripts/lib/consistency/reference_standards.py:35` `parse_reference_standards_entry`).
Consumes: `scripts/lib/consistency/reference_standards.py:35`; `config/review-rules/*.yaml`.
**Depends on:** S1-T5 · **Parallel:** —

- [ ] Step 1: Testmodul schreiben — Pfad-Liste über `sorted((_REPO_ROOT / "config" /
      "review-rules").glob("*.yaml"))`, YAML-Laden mit Fehlermeldung inkl. Dateiname.
- [ ] Step 2: `test_all_indexes_validate_against_schema()` als stdlib-Validator schreiben
      (`type`/`required`/`enum`/`pattern`/`items` selbst ausgewertet); Import-Fehler von
      `parse_reference_standards_entry` erzeugt `pytest.fail` statt `skip`.
- [ ] Step 3: `test_rule_ids_are_globally_unique()` und `test_one_prefix_per_file()` schreiben —
      Präfix-Menge je Datei hat genau ein Element und entspricht `domain`.
- [ ] Step 4: `test_standard_ref_is_list_in_d2_grammar()` schreiben — jeder Eintrag ist `str`,
      jeder parst gegen `parse_reference_standards_entry`; leere Liste ist zulässig.
- [ ] Step 5: `schemas/review-rules.schema.json` anlegen (kanonische Feldreihenfolge wie IC-3).
- [ ] Step 6: `python3 -m pytest tests/test_review_rules_index.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → rot für die Bestandsdaten (`FE-07`, `BE-07`, `DB-07` ohne `blocking`/`claim_type`;
      Semikolon-`standard_ref`; Skalar-`standard_ref`); das ist der beabsichtigte Red-Beleg.
- [ ] Step 7: Commit `test: pin review-rules schema and global id uniqueness`.

**Acceptance:** AC-7 (Testanteil), AC-10 (Eindeutigkeits-Anteil).

### Task S2-T2: Fünf Bestandsdateien normalisieren

**Files:** Modify `config/review-rules/backend.yaml`; Modify `config/review-rules/database.yaml`;
Modify `config/review-rules/frontend.yaml`; Modify `config/review-rules/security.yaml`;
Modify `config/review-rules/ui.yaml`
**Interfaces:** IC-3. Produces: `standard_ref` überall YAML-Liste im D2-Format; kanonische
Feldreihenfolge `id`, `title`, `severity_hint`, `blocking`, `claim_type`, `standard_ref`,
optional `source`/`asvs_level`; `BE-07`, `DB-07`, `FE-07` erhalten `blocking` und `claim_type`;
`security.yaml:17` `OWASP-A03;CWE-89;CWE-79;CWE-78` → vier Listeneinträge;
`ui.yaml:44` `"WCAG@2.2#3.2.4"` bleibt ein Eintrag; `frontend.yaml:46` `CWE-798` → `[CWE-798]`.
Consumes: Schema aus S2-T1; Bestandswortlaut der fünf Dateien.
**Depends on:** S2-T1 · **Parallel:** PG-S2-A (mit S2-T3)

- [ ] Step 1: `backend.yaml` — `BE-07` (`:54-57`) um `blocking` + `claim_type` ergänzen;
      alle `standard_ref`-Skalare in Ein-Element-Listen wandeln.
- [ ] Step 2: `database.yaml` — `DB-07` (`:47-50`) analog; leere `standard_ref` zu `[]`.
- [ ] Step 3: `frontend.yaml` — `FE-07` (`:47-50`) analog; `:46` `CWE-798` → Liste.
- [ ] Step 4: `security.yaml` — Semikolon-String `:17` und alle weiteren Semikolon-Strings in
      Listeneinträge zerlegen; `asvs_level` je Regel unverändert übernehmen.
- [ ] Step 5: `ui.yaml` — `:44` D2-Eintrag als Ein-Element-Liste; übrige Regeln auf Liste.
- [ ] Step 6: Feldreihenfolge in allen fünf Dateien kanonisch sortieren; Kommentar-Header,
      `version: 1` und `domain` byte-gleich lassen.
- [ ] Step 7: `python3 -m pytest tests/test_review_rules_index.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → die fünf Dateien grün, `ai.yaml` noch rot.
- [ ] Step 8: Commit `refactor: normalise review rule schema in five indexes`.

**Acceptance:** AC-7 (fünf von zehn Dateien).

### Task S2-T3: `ai.yaml` normalisieren, `AI-09`–`AI-14` anhängen, Guardian umstellen

**Files:** Modify `config/review-rules/ai.yaml`; Modify `agents/1-generic/ai-security-guardian.md`
**Interfaces:** IC-6 + IC-3. Produces: `AI-01`–`AI-08` byte-gleich im Regeltext, aber mit
`standard_ref: []` bzw. Liste; sechs neue Regeln `AI-09` Hallucinated dependencies,
`AI-10` Fabricated IAM actions, `AI-11` Insecure AI defaults, `AI-12` Brittle conditional logic,
`AI-13` Non-existent API endpoints, `AI-14` Leaked training-data patterns — `source:` nennt die
Guardian-Taxonomie; im Template die Tabelle `:52-57` auf `AI-09`–`AI-14`, der Vorkommen in
`:65` (`AIS-01` → `AI-09`) und `:71` (`**rule_id:** AI-NN (from rules index)`). Consumes:
`ai.yaml:1-100`; `ai-security-guardian.md:52-57`, `:65`, `:71`.
**Depends on:** S2-T1 · **Parallel:** PG-S2-A (mit S2-T2)

- [ ] Step 1: `AI-01`–`AI-08` auf Listen-Form normalisieren; Regeltexte, `source`-Blöcke und
      `severity_hint` byte-gleich lassen.
- [ ] Step 2: `AI-09`–`AI-14` in der festen Mapping-Reihenfolge anhängen (AIS-01 wird zu AI-09,
      AIS-02 zu AI-10, AIS-03 zu AI-11, AIS-04 zu AI-12, AIS-05 zu AI-13, AIS-06 zu AI-14);
      `blocking: true` nur wo die Guardian-Regel heute schon blockierend wirkt,
      sonst `false`; `claim_type` je Regel begründet.
- [ ] Step 3: Im Template die Regel-Tabelle `:52-57` auf `AI-09`–`AI-14` umstellen (Titel
      unverändert), `:65` von `AIS-01` auf `AI-09` ändern.
- [ ] Step 4: `:71` zu `**rule_id:** AI-NN (from rules index)`; `version` des Templates erhöhen.
- [ ] Step 5: `grep -Rn "AIS-" agents/` → 0 Treffer (AC-9).
- [ ] Step 6: `python3 -m pytest tests/test_review_rules_index.py -q --basetemp=/var/tmp/agent-meta-pytest`
      → alle zehn Dateien grün.
- [ ] Step 7: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit
      `refactor: unify ai rule id space and normalise guard rules`.

**Acceptance:** AC-7 (vollständig), AC-9, AC-15.

### Task S2-T4: Scheiben-Abschluss S2

**Files:** Modify `docs/plans/plan-2026-12-13-cross-cutting-778-rest.md`
**Interfaces:** Produces: Statuszeile `S2 complete`; Consumes: S2-T1–S2-T3.
**Depends on:** S2-T2, S2-T3 · **Parallel:** —

- [ ] Step 1: `python3 -m pytest tests/test_review_rules_index.py tests/test_review_fleet.py
      tests/test_contract_labels.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 2: `python3 scripts/sync.py --validate` und
      `python3 scripts/consistency-check.py` → rc 0.
- [ ] Step 3: `python3 -m pytest tests/test_context_compact_mode.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → Block-Budget ≤ 224 grün (AC-14).
- [ ] Step 4: Plan-Statuszeile `S2 complete`; Commit
      `docs: close plan slice s2 for cross-cutting findings 778`.

**Acceptance:** AC-7, AC-9, AC-10, AC-14, AC-15.

### Task S3-T1: Guard-Flip A + Welle 1 (35 Dateien)

**Files:** Modify `tests/test_no_role_routes_in_templates.py`; Modify
`agents/1-generic/ai-observability-engineer.md`, `release.md`, `database-reviewer.md`,
`ai-security-guardian.md`, `incident-responder.md`, `e2e-tester.md`,
`frontend-component-engineer.md`, `prompt-governor.md`, `refactoring-specialist.md`,
`ui-reviewer.md`, `ui-ux-designer.md`, `documenter.md`, `backend-reviewer.md`,
`product-manager.md`, `sre-engineer.md`, `code-reviewer.md`, `technical-writer.md`,
`dependency-auditor.md`, `llm-evaluator.md`, `proofreader.md`, `test-executor.md`,
`database-engineer.md`, `principal-developer.md`, `design-system-architect.md`,
`frontend-reviewer.md`, `rag-engineer.md`, `tester.md`, `accessibility-specialist.md`,
`app-lifecycle-governor.md`, `senior-developer.md`, `security-auditor.md`, `data-engineer.md`,
`copyeditor.md`, `ai-governance-engineer.md` (alle unter `agents/1-generic/`); Modify
`agents/2-platform/homeassistant-documenter.md`
**Interfaces:** IC-1 + IC-2 (Punkte 1, 4, 5, 7). Produces: in allen 35 Dateien genau **eine**
Zeile an Stelle des Delegations-Blocks, byte-gleich zu `_CENTRAL_POINTER`:

```text
**Handoff:** declared centrally in `config/role-defaults.yaml` (`handoff`) — do not restate targets here.
```

Außerdem: `_REFERENCE_PREFIX` (`:162`) und der `D-REFERENCE`-Zweig (`:443-444`) entfernt;
`"reference only"` aus `_BOUNDARY_LABEL_RE` (`:115-119`) entfernt; Test `:859` ersetzt durch
`test_no_delegation_reference_blocks_remain()`; neuer Test
`test_central_handoff_pointer_is_byte_identical()`. Consumes: `iter_scope_files()` (`:247`),
`classify_line()` (`:409`), `ROUTE_RATCHET` (`:180`, bleibt `frozenset()`),
`config/role-defaults.yaml`-Rollen; `D-CONDITIONAL`, `D-NONROLE`, `D-ESCALATION`, `D-PIPELINE`,
`D-ORCHESTRATOR` bleiben erhalten.
**Depends on:** S2-T4 · **Parallel:** —

- [ ] Step 1: Guard-Flip A — `_REFERENCE_PREFIX` löschen, `D-REFERENCE` aus `classify_line()`
      entfernen, `"reference only"` aus `_BOUNDARY_LABEL_RE` streichen; `ROUTE_RATCHET` bleibt
      `frozenset()`.
- [ ] Step 2: `_CENTRAL_POINTER` als Modul-Konstante aufnehmen; Fall `:859` durch
      `test_no_delegation_reference_blocks_remain()` ersetzen (Assertion über
      `find_findings()` + `iter_scope_files()`: keine `**Delegation (reference only):**`-Zeile
      im Scope); `test_central_handoff_pointer_is_byte_identical()` neu schreiben.
- [ ] Step 3: `python3 -m pytest tests/test_no_role_routes_in_templates.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot (Red-Beleg: 35 Blöcke, 1 Override).
- [ ] Step 4: In den 33 einzeiligen Blöcken den Block durch die Zeigerzeile ersetzen; Netto
      schrumpft jede Datei.
- [ ] Step 5: `release.md` (mehrzeiliger Block ab `:142`) und `homeassistant-documenter.md:258`
      einzeln umstellen; im `release.md`-Block enthaltene Handoff-Prosa entfällt ersatzlos.
- [ ] Step 6: In `senior-developer.md` die `{{#if ROLE_PRINCIPAL_DEVELOPER_ACTIVE}}`-Klausel aus
      dem Block entfernen (der Block verschwindet ganz); `principal-developer.md:175`-Satz
      „You never delegate scope work" bleibt erhalten.
- [ ] Step 7: In allen 35 Dateien `version` im Frontmatter erhöhen.
- [ ] Step 8: `python3 -m pytest tests/test_no_role_routes_in_templates.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün; `grep -Rn "Delegation (reference only)"
      agents/ rules/ snippets/` → 0 Treffer.
- [ ] Step 9: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit
      `refactor: replace template delegation blocks with one central handoff pointer`.

**Acceptance:** AC-1 (Wellen-1-Anteil), AC-4 (Guard-Flip A), AC-6, AC-15.

### Task S3-T2: Welle 2a — Boundary-/Section-Zeiger (12 Dateien)

**Files:** Modify `agents/1-generic/requirements.md`, `planner.md`, `se-validator.md`,
`se-integration-and-test-manager.md`, `validator.md`, `tester.md`, `data-engineer.md`,
`product-manager.md`, `ux-researcher.md`, `privacy-compliance-officer.md`, `feedback.md`,
`meta-feedback.md`
**Interfaces:** IC-1 (Sonderfall-Tabelle, Zeilen 1–6 und 14–19). Produces: `requirements.md`
ohne `## Boundary to`, aber mit einem Satz, der
`{{ARTIFACT_PLANS_DIR}}/plan-<YYYY-MM-DD>-<topic>.md` wörtlich enthält; `planner.md` mit
`**Scope:** starts on a concept, REQ, or bug; raw-idea scoping is not repeated here.`;
`se-validator.md` mit `Internal inspection is out of scope here; validate black-box behaviour
only.`; `se-integration-and-test-manager.md` mit `coordinate the V&V work of the specialized
roles below.`; `validator.md` `code quality is not checked here`; `tester.md` pfeilfreie
Negativform ohne Zielrollen; `data-engineer.md:28` und `product-manager.md:23` pfeilfreie
Negativform; `ux-researcher.md`/`privacy-compliance-officer.md` Boundary-Bullets ohne
Rollen-Pfeil; `feedback.md:105`/`meta-feedback.md:107` pfeilfreie Negativform. Consumes:
Zielwortlaute der IC-1-Sonderfall-Tabelle; Pin
`tests/test_spec_plan_locations.py:360-377`.
**Depends on:** S3-T1 · **Parallel:** —

- [ ] Step 1: `requirements.md` — die `## Boundary to`-Überschrift (Zielrolle `planner` im Titel)
      entfernen, Abschnitt
      als Selbstbeschränkung ohne Rollen-Dispatch neu formulieren; die Zeile mit
      `{{ARTIFACT_PLANS_DIR}}/plan-` wörtlich behalten (AC-2).
- [ ] Step 2: `planner.md` — die `## Boundary to`-Überschrift (Zielrolle `ideation`) durch den `**Scope:**`-Satz ersetzen;
      der Persist-Block `**Persisted to:** docs/plans/plan-<YYYY-MM-DD>-<topic>.md` bleibt
      byte-gleich (AC-3).
- [ ] Step 3: `se-validator.md:29` und `se-integration-and-test-manager.md:20` auf die
      vorgegebenen Sätze umstellen (kein `delegate to`).
- [ ] Step 4: `validator.md:105`, `tester.md:97`, `data-engineer.md:28`, `product-manager.md:23`
      pfeilfrei fassen; Negativ-Selbstbezug erhalten, Rollen nur in Klammern ohne
      Dispatch-Semantik.
- [ ] Step 5: `ux-researcher.md:102-106` und `privacy-compliance-officer.md:104-109` — Bullets
      behalten, Rollen-Pfeile entfernen (`D-CONDITIONAL` nur wo der positive
      `{{#if ROLE_<TARGET>_ACTIVE}}`-Zweig erhalten bleibt).
- [ ] Step 6: `feedback.md:105` und `meta-feedback.md:107` pfeilfrei umstellen; bestehende
      `{{#if}}`-Semantik nicht verlieren (sonst `test_repo_active_templates_have_no_inactive_mentions`
      rot).
- [ ] Step 7: `version` in allen zwölf Dateien erhöhen.
- [ ] Step 8: `python3 -m pytest tests/test_no_role_routes_in_templates.py
      tests/test_spec_plan_locations.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün
      (Guard noch auf Wellen-1-Stand, Pins AC-2/AC-3 grün).
- [ ] Step 9: `python3 scripts/sync.py --dry-run` fehlerfrei; Commit
      `docs: remove boundary-level role routes from twelve templates`.

**Acceptance:** AC-1 (Wellen-2a-Anteil), AC-2, AC-3, AC-15.

### Task S3-T3: Guard-Flip B + Welle 2b (8 Dateien)

**Files:** Modify `tests/test_no_role_routes_in_templates.py`; Modify
`agents/1-generic/concept-specifier.md`, `concept-reviewer.md`, `concept-architect.md`,
`bug-feature-analyzer.md`, `incident-responder.md`, `ideation.md`, `se-requirements.md`,
`se-senior-developer.md`
**Interfaces:** IC-2 (Punkte 2, 3, 6) + IC-1 (Sonderfälle `**Not your job:**`, Tabellenzellen,
Eskalationsliste). Produces: `**Boundary:**`/`**Scope:**` aus `_BOUNDARY_PREFIXES` (`:164`)
entfernt — es bleibt `**Not your job:**`, und auch dieser Prefix deckt keine Pfeile mehr
(Pfeil-Prüfung läuft vor der Zeilen-Exemption); `_ARROW_LIST_RE`-Treffer unter Boundary-Labels
sind Findings → `test_list_arrow_under_out_of_scope_label_is_allowed` (`:1042`) wird zu
`test_list_arrow_under_out_of_scope_label_is_flagged`; neuer Test
`test_no_imperative_delegate_prose()` (Zeichenfolge `delegate to ` in Scope-Dateien 0×, außer
`re-delegate to <orchestrator>`). Templates: Rollen in Klammern ohne Pfeil bei
`concept-specifier.md:105,133-136`, `concept-reviewer.md:138,173-179`,
`concept-architect.md:107,135-138`; `bug-feature-analyzer.md:82,84` Tabellenzellen ohne
Rollenzeiger; `incident-responder.md:94-95` pfeilfrei; `ideation.md:20` neuer Wortlaut;
`se-requirements.md:108` `D-CONDITIONAL` erhalten, `{{else}}`-Zweig rollenfrei;
`se-senior-developer.md:151` Eskalationsliste pfeilfrei. Consumes: `_BOUNDARY_LABEL_RE`
(`:115-119`, `"boundaries"` bleibt als Label für Nicht-Pfeil-Inhalte), `boundary_lines()` /
`boundary_section_lines()`, `marker_problems()` (`:315`).
**Depends on:** S3-T2 · **Parallel:** —

- [ ] Step 1: Guard-Flip B — `**Boundary:**`/`**Scope:**` aus `_BOUNDARY_PREFIXES` streichen;
      die Pfeil-Prüfung vor die Zeilen-Exemption ziehen, sodass `**Not your job:**` keine Pfeile
      mehr deckt.
- [ ] Step 2: `tests/test_no_role_routes_in_templates.py:1042` invertieren
      (`test_list_arrow_under_out_of_scope_label_is_flagged`) und
      `test_no_imperative_delegate_prose()` ergänzen; `config/active-set-references.yaml`
      **nicht** ändern (`re-delegate to` bleibt ausgenommen).
- [ ] Step 3: `python3 -m pytest tests/test_no_role_routes_in_templates.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → rot (Red-Beleg für die acht Dateien).
- [ ] Step 4: `concept-specifier.md`, `concept-reviewer.md`, `concept-architect.md` — Rollen in
      Klammern, Pfeile entfernt; die Abschnitts-Prosa (`:133-136`, `:173-179`, `:135-138`)
      inhaltlich unverändert bis auf die Pfeile.
- [ ] Step 5: `bug-feature-analyzer.md:82,84` — Tabellenspalte bleibt, Zelle ohne Rollenzeiger
      (z. B. „a ticket is filed by the feedback path" bzw. „a formal requirement follows").
- [ ] Step 6: `incident-responder.md:94-95` — Ziel ohne Rollenzeiger: das Post-Mortem wird
      „blameless" zugestellt, der Hotfix erhält „root cause + affected module as context"; keine
      Rollennamen, keine Pfeile.
- [ ] Step 7: `ideation.md:20` auf `and leave the output ready to be formalized.` umstellen;
      `se-requirements.md:108` `D-CONDITIONAL` prüfen; `se-senior-developer.md:151` pfeilfrei.
- [ ] Step 8: `version` in allen acht Dateien erhöhen;
      `python3 -m pytest tests/test_no_role_routes_in_templates.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün, `ROUTE_RATCHET` leer.
- [ ] Step 9: `grep -Rn "delegate to " agents/ rules/ snippets/` (ohne `re-delegate to`) → 0;
      `python3 scripts/sync.py --dry-run` fehlerfrei; Commit
      `refactor: drop remaining role routes and close the guard loopholes`.

**Acceptance:** AC-1 (vollständig), AC-4, AC-5, AC-6, AC-15.

### Task S3-T4: Zentrale Verankerung (IC-8)

**Files:** Modify `config/role-defaults.yaml`
**Interfaces:** IC-8. Produces: genau zwei Kommentarzeilen nach `:6`, vor `roles:`:

```text
# Handoff targets are declared HERE (`handoff.target_roles`), not in the agent templates:
# templates carry at most one pointer line (see tests/test_no_role_routes_in_templates.py).
```

Consumes: bestehende Kommentare `:1-6`; `check_handoff_contracts`
(`scripts/consistency-check.py:275`).
**Depends on:** S3-T3 · **Parallel:** —

- [ ] Step 1: Kommentarzeilen exakt nach `:6` einfügen; `roles:` beginnt weiterhin bei `:8`.
- [ ] Step 2: Kein neues Feld, keine Änderung an `routing` oder an bestehenden
      `handoff.target_roles`/`input_contracts` (AC-11).
- [ ] Step 3: `python3 scripts/consistency-check.py` → `check_handoff_contracts` grün; der
      Befund zu `concept-reviewer` (`:1241`) wird **nicht** gefixt, sondern als Q7-Notiz an
      `main_chat` gemeldet.
- [ ] Step 4: `git diff --stat config/role-defaults.yaml` zeigt ausschließlich `+`-Zeilen im
      Kopfbereich; Commit `docs: declare the central handoff source in role defaults`.

**Acceptance:** AC-11, AC-6 (Verweisziel der Zeigerzeile).

### Task S3-T5: Rebaseline der generierten Artefakte

**Files:** Regenerate `tests/fixtures/ac01-baseline/hashes.json`; Regenerate
`.meta-config/generated-file-hashes.json`; Regenerate 29 Golden-Kopien unter
`tests/fixtures/slimming-golden/` (Welle 1: `release`, `incident-responder`, `e2e-tester`,
`frontend-component-engineer`, `refactoring-specialist`, `ui-ux-designer`, `documenter`,
`product-manager`, `code-reviewer`, `technical-writer`, `dependency-auditor`, `test-executor`,
`principal-developer`, `design-system-architect`, `tester`, `accessibility-specialist`,
`app-lifecycle-governor`, `senior-developer`, `data-engineer`; Welle 2: `requirements`,
`planner`, `ideation`, `validator`, `concept-specifier`, `concept-reviewer`,
`concept-architect`, `feedback`, `meta-feedback`, `bug-feature-analyzer`); Regenerate 34 Exporte
`standalone/agents/<rolle>.md` für die Wellen-1-Rollen
**Interfaces:** AC-16 (Rebaseline-Kontrakt). Produces: regenerierte Baseline-/Golden-/Export-Dateien aus dem
aktuellen Render-Stand; `intern-developer.md` und `orchestrator.md` in
`tests/fixtures/slimming-golden/` bleiben byte-gleich. Consumes: `scripts/rebaseline.py`
(`--reason`, `--check-only`), alle Template-Änderungen aus S3-T1–S3-T3.
**Depends on:** S3-T4 · **Parallel:** —

- [ ] Step 1: `python3 scripts/rebaseline.py --check-only --root .` → Drift-Liste als
      Arbeitsgrundlage (Q10: die Liste ist die Wahrheit, nicht Handpflege).
- [ ] Step 2: `python3 scripts/rebaseline.py --reason "778 F-2 routing pointer consolidation" --root .`
      ausführen; keine Datei manuell nachbearbeiten.
- [ ] Step 3: `git diff --stat` gegenprüfen — ausschließlich generierte Pfade geändert;
      `intern-developer.md` und `orchestrator.md` erscheinen **nicht** im Diff (F-6/Non-Goal).
- [ ] Step 4: `python3 scripts/rebaseline.py --check-only --root .` → clean.
- [ ] Step 5: `python3 -m pytest tests/test_generated_file_drift.py tests/test_spec_plan_locations.py
      -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 6: Commit `chore: rebaseline generated templates after routing consolidation`.

**Acceptance:** AC-16 (Rebaseline-Anteil), AC-14 (Rollen-Satz unverändert).

### Task S3-T6: Scheiben-Abschluss S3

**Files:** Modify `docs/plans/plan-2026-12-13-cross-cutting-778-rest.md`
**Interfaces:** Produces: Statuszeile `S3 complete` inklusive Q3-Messzahl und Wellen-Commit-Zahl;
Consumes: S3-T1–S3-T5.
**Depends on:** S3-T5 · **Parallel:** —

- [ ] Step 1: `python3 -m pytest tests/test_no_role_routes_in_templates.py
      tests/test_contract_labels.py tests/test_context_compact_mode.py -q
      --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 2: `grep -Rn "Delegation (reference only)" agents/ rules/ snippets/` → 0;
      `grep -Rn "## Boundary to" agents/` → 0.
- [ ] Step 3: `python3 scripts/sync.py --dry-run`, `python3 scripts/sync.py --validate`,
      `python3 scripts/consistency-check.py` → rc 0.
- [ ] Step 4: Q3-Messzahl (Treffer außerhalb `agents/1-generic` beim Slice-Start, gemessen
      2026-12-13: 1 Datei / 1 Block) im Planstatus festhalten.
- [ ] Step 5: Plan-Statuszeile `S3 complete`; Commit
      `docs: close plan slice s3 for cross-cutting findings 778`.

**Acceptance:** AC-1, AC-4, AC-5, AC-6, AC-11, AC-14, AC-15, AC-16.

### Task S4-T1: Provenienz-Doc: Kopf und Quellklassen

**Files:** Create `docs/analysis/analysis-2026-12-13-review-provenance-778.md`
**Interfaces:** IC-10. Produces: Dokumentkopf (`Status: FINAL`, Datum 2026-12-13,
`spec-id: SPEC-cross-cutting-778-rest`, Bezug #778 F-5) plus Abschnitt
`## Quellklassen und Prüfstatus` mit den zwei erlaubten Werten: `Quellklasse` ∈ {`a` = interner
Literatur-Index (Chunks/Score, `docs/plans/2026-10-04-oreilly-cybersecurity-2026-role-enrichment.md:12-13`),
`b` = verifizierter Online-Standard mit URL/Version}; `Prüfstatus` ∈
{`übernommen (nicht erneut geprüft)`, `online verifiziert (<Datum>)`}. Consumes: D7-Notiz
`docs/plans/2026-09-12-literature-anchored-agent-improvements-plan.md:312,386-389`.
**Depends on:** S3-T6 · **Parallel:** —

- [ ] Step 1: Dokumentkopf anlegen (Titel, Status, Datum, `spec-id`, Issue-Bezug).
- [ ] Step 2: `## Quellklassen und Prüfstatus` mit beiden Wertebereichen als Definitionstabelle
      schreiben; keine dritte Klasse erfinden.
- [ ] Step 3: `## Umfang` — die zehn Rollen nennen und festhalten, dass die Anker aus dem
      `reference_standards`-Frontmatter stammen (keine neue Semantik an F-1).
- [ ] Step 4: Commit `docs: open review provenance analysis for finding f5`.

**Acceptance:** AC-13 (Kopf-/Werteanteil).

### Task S4-T2: Provenienz-Tabelle, Teil 1 (fünf Rollen)

**Files:** Modify `docs/analysis/analysis-2026-12-13-review-provenance-778.md`
**Interfaces:** IC-10. Produces: Tabellenkopf
`| Rolle | Domäne/Regeldatei | Literatur-/Standard-Anker | Quellklasse | Prüfstatus |` und die
Zeilen `code-reviewer` (`code.yaml`), `concept-reviewer` (`concept.yaml`),
`frontend-reviewer` (`frontend.yaml`), `backend-reviewer` (`backend.yaml`),
`database-reviewer` (`database.yaml`); Anker-Spalte zitiert die Frontmatter-Werte der Rolle.
Consumes: `agents/1-generic/<rolle>.md`-Frontmatter `reference_standards`; `config/review-rules/`.
**Depends on:** S4-T1 · **Parallel:** —

- [ ] Step 1: Tabellenkopf mit genau fünf Spalten anlegen.
- [ ] Step 2: Fünf Zeilen schreiben; je Zeile `Quellklasse` ∈ {a, b} und `Prüfstatus` aus dem
      erlaubten Wertepaar.
- [ ] Step 3: Anker-Spalte gegen das jeweilige Frontmatter prüfen (bei fehlendem Anker `—` mit
      Quellklasse `a`, Prüfstatus `übernommen (nicht erneut geprüft)`).
- [ ] Step 4: Commit `docs: document provenance for five review roles`.

**Acceptance:** AC-13 (Zeilenanteil 1).

### Task S4-T3: Provenienz-Tabelle, Teil 2 (fünf Rollen)

**Files:** Modify `docs/analysis/analysis-2026-12-13-review-provenance-778.md`
**Interfaces:** IC-10. Produces: die Zeilen `ui-reviewer` (`ui.yaml`), `security-auditor`
(`security.yaml`), `ai-security-guardian` (`ai.yaml`), `dependency-auditor`
(`dependency.yaml`), `accessibility-specialist` (`accessibility.yaml`); damit genau zehn
Rollenzeilen. Consumes: S4-T2-Tabellenformat; `accessibility-specialist.md:6-9`
(`WCAG 2.2`, `WAI-ARIA 1.2`, `EN 301 549`).
**Depends on:** S4-T2 · **Parallel:** —

- [ ] Step 1: Fünf weitere Zeilen im selben Format ergänzen; Gesamtzahl 10 prüfen.
- [ ] Step 2: `accessibility-specialist`-Zeile nennt die drei Frontmatter-Anker wörtlich;
      `security-auditor`-Zeile nennt `OWASP ASVS 5.0` aus `security.yaml`.
- [ ] Step 3: Kein Rollen-Eintrag ohne Zeile; keine Zeile außerhalb der zehn Rollen.
- [ ] Step 4: Commit `docs: complete provenance table for ten review roles`.

**Acceptance:** AC-13 (vollständig).

### Task S4-T4: Index-Zeile und Abschluss S4

**Files:** Modify `docs/INDEX.md`; Modify `docs/plans/plan-2026-12-13-cross-cutting-778-rest.md`
**Interfaces:** Produces: eine neue Zeile in `## analysis` für das Provenienz-Dokument im Muster
`:30-37` (Kopfzahl des Abschnitts um 1 erhöhen); Plan-Statuszeile `S4 complete`.
Consumes: S4-T1–S4-T3.
**Depends on:** S4-T3 · **Parallel:** —

- [ ] Step 1: Index-Zeile einfügen (Titel, Status `FINAL`, Datum 2026-12-13).
- [ ] Step 2: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → keine
      `doc-index.missing-entry` für das neue Dokument.
- [ ] Step 3: Plan-Statuszeile `S4 complete`; Commit
      `docs: index review provenance analysis`.

**Acceptance:** AC-13, AC-16 (Index-Anteil).

### Task S5-T1: MCP-Doc: Kopf und Kontext

**Files:** Create `docs/analysis/analysis-2026-12-13-mcp-tool-needs-778.md`
**Interfaces:** IC-9. Produces: Dokumentkopf (`Status: FINAL`, Datum 2026-12-13,
`spec-id: SPEC-cross-cutting-778-rest`, Bezug #778 F-4) plus `## Kontext` mit D5-Zitat
(`docs/plans/2026-09-12-literature-anchored-agent-improvements-plan.md:366-375`), der
Feststellung „kein neuer MCP-Server in diesem Batch" und dem Verweis auf die vier Items.
Consumes: D5-Notiz; `scripts/lib/artifact_locations.py:179-182` (Namensschema `kind: analysis`).
**Depends on:** S4-T4 · **Parallel:** —

- [ ] Step 1: Dokumentkopf und `## Kontext` schreiben; D5-Fundstelle wörtlich zitieren.
- [ ] Step 2: Festhalten, dass `config/skills-registry.yaml` in diesem Slice unverändert bleibt.
- [ ] Step 3: Commit `docs: open mcp tool needs analysis for finding f4`.

**Acceptance:** AC-12 (Kontext-Anteil).

### Task S5-T2: Item-Tabelle (vier Entscheidungen)

**Files:** Modify `docs/analysis/analysis-2026-12-13-mcp-tool-needs-778.md`
**Interfaces:** IC-9. Produces: `## Items` mit genau vier Zeilen und den Spalten
`Item | Entscheidung | Manueller Pfad | Folge-Issue`: OpenTelemetry GenAI (Observability),
RAG/Embedding-Retrieval (über das Knowledge-Wiki), Confluence/Jira/Notion (`export-manager`,
manuell + Idempotenz), LiteLLM/OpenRouter (out of scope, späteres Design). Jede Entscheidung
lautet „kein neuer MCP-Server in diesem Batch"; jede Zeile nennt den manuellen Pfad und die
Folge-Issue-Aussage. Consumes: S5-T1-Kontext; `scripts/lib/artifact_locations.py:179-182`.
**Depends on:** S5-T1 · **Parallel:** —

- [ ] Step 1: Tabellenkopf mit den vier Pflichtspalten anlegen (keine fünfte Spalte).
- [ ] Step 2: Vier Item-Zeilen schreiben; je Zeile Entscheidung, manueller Pfad, Folge-Issue.
- [ ] Step 3: Zeilenzahl auf genau 4 prüfen; keine Items außerhalb der vier.
- [ ] Step 4: Commit `docs: decide mcp tool needs per item`.

**Acceptance:** AC-12 (Item-Anteil).

### Task S5-T3: Nicht-Entschieden und Trace

**Files:** Modify `docs/analysis/analysis-2026-12-13-mcp-tool-needs-778.md`
**Interfaces:** IC-9. Produces: `## Nicht-Entschieden` (Server-Auswahl, Auth, Tool-Domänen,
Änderungen an `config/skills-registry.yaml` bleiben einem separaten MCP-Design-Issue
vorbehalten) und `## Trace` (`spec-id: SPEC-cross-cutting-778-rest`, D5, WP13).
Consumes: S5-T1/S5-T2.
**Depends on:** S5-T2 · **Parallel:** —

- [ ] Step 1: `## Nicht-Entschieden` mit den vier zurückgestellten Entscheidungsfeldern schreiben.
- [ ] Step 2: `## Trace` mit `spec-id`, D5-Verweis und WP13-Zuordnung ergänzen.
- [ ] Step 3: Commit `docs: scope out undecided mcp design questions`.

**Acceptance:** AC-12 (Abgrenzungs-Anteil).

### Task S5-T4: Index-Zeilen und Abschluss

**Files:** Modify `docs/INDEX.md`; Modify `docs/plans/plan-2026-12-13-cross-cutting-778-rest.md`
**Interfaces:** Produces: eine `## analysis`-Zeile für das MCP-Dokument, die fehlende
`## specs`-Zeile für `specs/2026-12-13-cross-cutting-findings-778-spec.md` und die
`## plans`-Zeile für diesen Plan (Vorlage `:110-111`); Plan-Status `complete`. Consumes:
S5-T1–S5-T3.
**Depends on:** S5-T3 · **Parallel:** —

- [ ] Step 1: Drei Index-Zeilen einfügen (analysis, specs, plans) — die Spec-Zeile fehlt heute
      (gemessen 2026-12-13).
- [ ] Step 2: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → keine
      `doc-index.missing-entry` für die drei neuen Dokumente, keine für Spec und Plan.
- [ ] Step 3: `python3 -m pytest tests/test_spec_plan_locations.py tests/test_doc_index_policy.py
      -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 4: Plan-Status `complete`; Commit `docs: index cross-cutting 778 spec, plan and analyses`.

**Acceptance:** AC-12, AC-13, AC-16 (Index-Anteil), AC-14.

## Verifikations-Kommandos je Scheibe

Nur benannt, nicht ausgeführt (kein Bash in der Planerstellung).

**S1** (`feat/cross-cutting-778-s1`):
`python3 -m pytest tests/test_review_fleet.py tests/test_contract_labels.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
`python3 scripts/sync.py --dry-run` · `python3 scripts/sync.py --validate` ·
`python3 scripts/consistency-check.py` ·
`grep -c "rules-index" agents/1-generic/{code-reviewer,concept-reviewer,accessibility-specialist,dependency-auditor}.md` (je 1) ·
`grep -Rc "MERGE_SCORE" agents/1-generic/{code-reviewer,concept-reviewer,accessibility-specialist,dependency-auditor}.md` (0)

**S2** (`feat/cross-cutting-778-s2`): dieselben vier Läufe plus
`python3 -m pytest tests/test_review_rules_index.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
`grep -Rn "AIS-" agents/` (0) ·
`grep -c "standard_ref: \[\]" config/review-rules/*.yaml` ·
`grep -c "AI-1[0-4]" config/review-rules/ai.yaml` (5)

**S3** (`feat/cross-cutting-778-s3`, Welle 1/2a/2b als drei Commits):
`python3 -m pytest tests/test_no_role_routes_in_templates.py tests/test_review_fleet.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
`python3 -m pytest tests/test_context_compact_mode.py tests/test_contract_labels.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
`grep -Rn "Delegation (reference only)" agents/ rules/ snippets/` (0) ·
`grep -Rn "## Boundary to" agents/` (0) ·
`grep -Rn "delegate to " agents/ rules/ snippets/` (nur `re-delegate to`) ·
`grep -c "_CENTRAL_POINTER" agents/1-generic/*.md` ·
`python3 scripts/rebaseline.py --check-only --root .` (clean) ·
`python3 scripts/sync.py --dry-run` · `python3 scripts/sync.py --validate` ·
`python3 scripts/consistency-check.py`

**S4** (`feat/cross-cutting-778-s4`):
`python3 scripts/doc-index-check.py --index docs/INDEX.md` ·
`grep -c "^| \`\?\(code-reviewer\|concept-reviewer\|frontend-reviewer\|backend-reviewer\|database-reviewer\|ui-reviewer\|security-auditor\|ai-security-guardian\|dependency-auditor\|accessibility-specialist\)" docs/analysis/analysis-2026-12-13-review-provenance-778.md` (10) ·
`python3 scripts/sync.py --dry-run`

**S5** (`feat/cross-cutting-778-s5`):
`python3 scripts/doc-index-check.py --index docs/INDEX.md` ·
`python3 -m pytest tests/test_spec_plan_locations.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
`grep -c "^| " docs/analysis/analysis-2026-12-13-mcp-tool-needs-778.md` (Item-Tabelle = 4 Datenzeilen) ·
`python3 scripts/sync.py --dry-run`

## Risiko- und Blast-Radius

- **R-1 (Ratchet `tests/test_contract_labels.py`):** `:114-182` verlangt `STATUS:`/`RESULT:`/
  `ARTIFACTS:` in jedem Vertrags-Template. Beim Entfernen eines Delegations-Blocks darf kein
  Marker mitverschwinden. Minderung: AC-15 in jedem Scheiben-Abschluss; S3-T1/T2/T3 prüfen die
  Markerzählung nach jedem Wellen-Commit.
- **R-2 (Block-Budget):** `tests/test_context_compact_mode.py:607-644` pinnt den
  Compact-Managed-Block auf **≤ 224 Zeilen** (aktuell exakt am Limit, `:611`, `:641`). Die
  Scheiben ändern die Rollen-Menge nicht und die Zeigerzeile ersetzt längere Blöcke; die vier
  `<rules-index>`-Blöcke vergrößern nur Template-Dateien, nicht den Managed-Block. Minderung:
  AC-14 nach S1/S2/S3/S5; `context_size`-Grenzen sind bewusst **nicht** Teil dieses Slice
  (Spec R5).
- **R-3 (Golden-/Hash-Baselines):** `tests/fixtures/ac01-baseline/hashes.json`,
  `tests/fixtures/slimming-golden/*` (29 berührte Kopien) und
  `.meta-config/generated-file-hashes.json` müssen regeneriert werden; Hand-Edits werden vom
  Drift-Test erkannt. Minderung: eigener Task S3-T5, ausschließlich über
  `scripts/rebaseline.py`; `intern-developer.md`/`orchestrator.md`-Goldens als Negativ-Assert
  (F-6/Non-Goal).
- **R-4 (Guard-Fehlalarme):** die Verschärfung könnte legitime Formen treffen
  (Vergleichstabellen, `re-delegate to`, `D-ESCALATION`, `D-PIPELINE`). Minderung: nur
  `D-REFERENCE`, `reference only`, `**Boundary:**`/`**Scope:**` und die Pfeil-Freistellung unter
  `**Not your job:**` entfallen; `D-CONDITIONAL`/`D-NONROLE`/`D-ESCALATION`/`D-ORCHESTRATOR`
  bleiben; beide Seiten sind durch Fixture-Tests abgedeckt (`:1003-1128`).
- **R-5 (Q3 — Guard-Verschärfung trifft `rules/`, `snippets/`, `agents/2-platform`):** gemessen
  2026-12-13: `snippets/` 0 Treffer; `rules/` 0 neue Treffer (Arrow-Zeilen dort sind
  `D-NONROLE`- oder `D-CONDITIONAL`-gedeckt, z. B. `rules/1-generic/use-orchestrator.md:11`
  mit `ALLES` als linker Seite); `agents/2-platform` **1** Treffer
  (`homeassistant-documenter.md:258`), der in Welle 1 mitbereinigt wird. **Messpunkt beim
  Slice-Start**, nicht Annahme: S3-T1-Step 3 und S3-T6-Step 4 wiederholen die Messung und
  halten die Zahl im PR fest.
- **R-6 (Überlappung #1014 — nur Befund):** #1014 (Per-Role-Evidenz-Rollout) und dieser Slice
  fassen dieselben Review-Templates an. Reihenfolge laut Spec Q5: #778-Rest zuerst
  (Struktur/Guard/Indizes), #1014 danach (Inhalt/Evidenz). Kein paralleler PR auf denselben
  Dateien; die Berührung wird hier nur benannt, nicht bearbeitet.
- **R-7 (Überlappung #885 — nur Befund):** #885 (Framework-Konformitäts-Audit, Baseline
  `beta.1`) behandelt `main_chat`; dieser Plan ändert #885 nicht und schließt es nicht. Der
  Guard selbst ist #885-Vorarbeit (`:839` `test_885_negative_anchors_are_flagged`), bleibt aber
  im selben Testmodul.
- **R-8 (1510-Pin):** `requirements.md` muss den Satz mit `{{ARTIFACT_PLANS_DIR}}/plan-` behalten
  (AC-2), obwohl der `## Boundary to`-Abschnitt fällt; `planner.md` muss
  `**Persisted to:** docs/plans/plan-<YYYY-MM-DD>-<topic>.md` byte-gleich behalten (AC-3).
  Minderung: S3-T2-Step 1/2 und der Pin-Lauf in Step 8.
- **R-9 (ID-Churn `AIS`→`AI`):** externe Notizen könnten `AIS-0x` zitieren. Minderung: Mapping
  in S2-T3-Step 2 dokumentiert (`source`-Feld nennt die Guardian-Taxonomie); `grep -Rn "AIS-"`
  als Abschluss-Assert.
- **R-10 (Doku-Index):** zwei neue Analyse-Dokumente, eine fehlende Spec-Zeile und dieser Plan
  ohne `docs/INDEX.md`-Eintrag erzeugen `doc-index.missing-entry` (#1314-Politik). Minderung:
  S4-T4 und S5-T4.
- **R-11 (Slice-Größe S3):** 51 Templates + Guard + Rebaseline in einem PR. Minderung: drei
  Commits (Welle 1 / 2a / 2b) im selben PR, Welle 1 mechanisch, Welle 2 inhaltlich begründet;
  Guard bleibt während Welle 1 auf `D-REFERENCE`-Flip und flippt die Boundary-Pfeile erst in
  Welle 2b.

## Offene Punkte (aus Spec Q1–Q10, planrelevant)

1. **Q1 — Guard zusätzlich im `consistency-check`?** Nein (D2): eine Implementierung, kein
   Parallel-Check; Beobachtung ausschließlich über CI-Pytest. **Folge:** `scripts/` bleibt in
   allen Tasks unverändert; R-11/R-4 stützen sich auf den Test-Guard.
2. **Q2 — Herkunft der Regel-Inhalte?** Ableitung aus dem jeweiligen Rollen-Template, keine neue
   Literatur-Recherche; `standard_ref` nur aus bereits genannten Standards. **Folge:** S1-T2
   und S5 (keine Recherche-Aufgabe im Plan).
3. **Q3 — Trifft die Verschärfung `rules/`/`snippets/`/`agents/2-platform`?** Gemessen
   2026-12-13: 1 Treffer (`agents/2-platform/homeassistant-documenter.md:258`), `rules/` und
   `snippets/` 0 neue Treffer. **Folge:** in Welle 1 mitbereinigt; Messwiederholung in S3-T1
   und S3-T6, Zahl im PR.
4. **Q4 — `CONCEPT-` verwechselbar mit dem `concept-*`-Rollen-Cluster?** Nein, Präfix meint die
   Domäne. **Folge:** `config/review-rules/concept.yaml`, keine Umbenennung.
5. **Q5 — Überlappung mit #1014:** #778-Rest zuerst, #1014 danach. **Folge:** S3 startet nach
   S1+S2; kein paralleler PR auf denselben Templates (R-6).
6. **Q6 — Überlappung mit #885:** wird von `main_chat` behandelt, hier unverändert. **Folge:**
   keine Issue-Administration in diesem Plan (R-7).
7. **Q7 — fehlendes `handoff.target_roles` bei `concept-reviewer` (`:1241`)?** In diesem Slice
   **nicht** beheben (AC-11 schließt `handoff`-Änderungen aus). **Folge:** S3-T4-Step 3 meldet
   den Befund als Notiz an `main_chat`/`feedback`.
8. **Q8 — Regel-IDs über 99?** Nein, `\d{2}` bleibt. **Folge:** Schema-Pattern in S2-T1 fixiert
   das Format.
9. **Q9 — `code.yaml` statt `cr.yaml`?** Ja, Dateien sind nach Domäne benannt. **Folge:** S1-T2
   legt `code.yaml` an; `RULES_DOMAIN_BY_ROLE` mappt `code-reviewer` → `code`.
10. **Q10 — Golden-Regeneration für alle 53 Templates?** Nur für die vorhandenen Golden-Kopien
    (29 gemessen). **Folge:** S3-T5 nutzt die `--check-only`-Liste als Wahrheit, keine
    Handpflege.

Zusätzlich (Plan-Ableitungen, freigabepflichtig):

11. **O-1 — Welle 2 ist dreigeteilt (2a/2b) statt zweigeteilt:** Die Spec nennt „zwei Wellen";
    dieser Plan committet Welle 1, 2a und 2b getrennt, damit jeder Guard-Flip von einem grünen
    Lauf abgeschlossen wird (Welle 2a = Boundary/Section-Zeiger, Welle 2b = `**Not your job:**`
    + Tabellenzellen + Guard-Flip B). Kein inhaltlicher Zusatz-Scope.
12. **O-2 — Zählabweichung Dateien:** Die Spec schätzt „≈ 81"; dieser Plan enumeriert 135 Pfade
    (8 neu, 70 hand-editiert, 65 regeneriert). Die Differenz entsteht, weil die Spec die 34
    `standalone/`-Exporte und die 29 Golden-Kopien nicht einzeln zählt und die Wellen-2-Tabelle
    (20 Zeilen) als „19" summiert. Kein Scope-Zuwachs.
13. **O-3 — Spec-Zahl „53 Templates":** gemessen sind es 34 Wellen-1-Templates + 16 zusätzliche
    Wellen-2-Templates = **50** in `agents/1-generic`, plus 1 Plattform-Override = **51**. Die
    Differenz zu „53" ist die Doppelzählung der vier Überschneidungen
    (`incident-responder`, `tester`, `data-engineer`, `product-manager`).
14. **O-4 — `config/routing/reviewers.yaml`:** bleibt unverändert (Spec-Non-Goal „keine
    Routing-Änderung"); `tests/test_review_fleet.py:99` prüft nur die vier Fleet-Rollen. Die vier
    neuen Domänen-Rollen brauchen dort keinen Eintrag, weil sie keine Fleet-Rollen sind (D5).

## Nicht-Ziele

- **F-1 nicht anfassen:** keine Änderung an `REFERENCE_STANDARDS_FIELD`,
  `check_reference_standards`, der D2-Grammatik `"<STANDARD>[@<version>][#<section>]"` oder am
  Schema-Default `reference_standards` in `frontmatter-strip-fields`.
- **F-6 nicht anfassen:** `provider-expert` und `intern-developer` bleiben byte-gleich
  (inklusive ihrer Golden-Kopie `tests/fixtures/slimming-golden/intern-developer.md`).
- **Keine neuen Agenten-Rollen**, keine Rollen-Löschung, kein neuer Platzhalter, kein neues
  Schema-Feld, kein `MERGE_SCORE` in den vier Domänen-Templates.
- **Keine Literatur-Neu-Recherche** (Q2): Regel- und Provenienz-Inhalte leiten sich aus dem
  Bestand ab; kein Online-Abruf im Slice.
- **Kein zweiter Guard in `scripts/`** und keine Änderung an
  `config/active-set-references.yaml`.
- **Keine Issue-Administration:** #1014/#885 werden weder geschlossen noch kommentiert noch
  zusammengelegt.
- **Keine Umsetzung durch diesen Plan** und keine Commits/Pushes/PRs im Rahmen der
  Planerstellung.

## Self-Review (Spec ↔ Task ↔ Pin)

| AC | IC | Task(s) | Pin / Nachweis |
|---|---|---|---|
| AC-1 | IC-1, IC-2 | S3-T1, S3-T2, S3-T3 | `grep -Rn "Delegation (reference only)"` = 0; `test_no_delegation_reference_blocks_remain`; `test_no_imperative_delegate_prose` |
| AC-2 | IC-1 | S3-T2 | `tests/test_spec_plan_locations.py::test_requirements_references_only_the_canonical_plan_dir` (`:371-376`) |
| AC-3 | IC-1 | S3-T2 | `test_rendered_planner_keeps_one_persisted_path` (`:360-368`) |
| AC-4 | IC-2 | S3-T1, S3-T3 | `test_no_uncovered_role_routes_in_templates` (`:662`), `test_route_ratchet_only_shrinks` (`:669`), `test_list_arrow_under_out_of_scope_label_is_flagged` (invertiert aus `:1042`) |
| AC-5 | IC-2.6 | S3-T3 | `test_no_imperative_delegate_prose` (Ausnahme `re-delegate to`) |
| AC-6 | IC-2.5 | S3-T1, S3-T4 | `test_central_handoff_pointer_is_byte_identical`, `_CENTRAL_POINTER` |
| AC-7 | IC-3, IC-7.2 | S2-T1, S2-T2, S2-T3 | `test_all_indexes_validate_against_schema`, `test_standard_ref_is_list_in_d2_grammar`; FE-07/BE-07/DB-07 nachgezogen |
| AC-8 | IC-4, IC-5 | S1-T2, S1-T3, S1-T4 | `test_domain_rules_index_section`, `test_domain_rules_indexes_cite_ids_matching_templates`, `grep -c "MERGE_SCORE"` = 0 |
| AC-9 | IC-6 | S2-T3 | `grep -Rn "AIS-" agents/` = 0; `AI-09`–`AI-14` in `ai.yaml`; `AI-01`–`AI-08` byte-gleich |
| AC-10 | IC-7 | S1-T1, S1-T5, S2-T4 | `FLEET_ROLES` unverändert (5, `:15-22`), `RULES_DOMAIN_BY_ROLE`, `test_rule_ids_are_globally_unique` |
| AC-11 | IC-8 | S3-T4 | `git diff --stat config/role-defaults.yaml` nur Kopfkommentar; `check_handoff_contracts` grün; `orchestrator.md` unverändert |
| AC-12 | IC-9 | S5-T1, S5-T2, S5-T3 | vier Item-Zeilen mit `Item \| Entscheidung \| Manueller Pfad \| Folge-Issue`; `config/skills-registry.yaml` unverändert |
| AC-13 | IC-10 | S4-T1, S4-T2, S4-T3 | 10 Rollenzeilen; `Quellklasse` ∈ {a,b}; `Prüfstatus` ∈ {`übernommen (nicht erneut geprüft)`, `online verifiziert (Datum)`} |
| AC-14 | — | S1-T5, S2-T4, S3-T6, S5-T4 | `test_compact_managed_block_stays_within_progressive_disclosure_budget` (`:607-644`, ≤ 224); Rollen-Satz unverändert |
| AC-15 | — | S1-T3, S1-T4, S2-T3, S3-T1, S3-T2, S3-T3, S1-T5, S2-T4, S3-T6 | `tests/test_contract_labels.py` (`:114-182`) grün; `version` je Template erhöht (`frontmatter.py:49-56`) |
| AC-16 | — | S3-T5, S3-T6, S4-T4, S5-T4 | `rebaseline.py --check-only` clean; `sync.py --validate`; `consistency-check.py`; `doc-index-check.py` ohne `doc-index.missing-entry` |

**Datei-Abdeckung:** alle 135 in `## File Structure` genannten Pfade kommen in mindestens einem
`Files:`-Block vor — S1: 9 Dateien (S1-T1–S1-T4); S2: 9 (S2-T1–S2-T3); S3: 51 Templates
(S3-T1: 35, S3-T2: 12, S3-T3: 8 — 4 Überschneidungen zwischen den Wellen), Guard (S3-T1 und
S3-T3), `role-defaults` (S3-T4), 2 Baseline-JSONs + 29 Goldens + 34 `standalone`-Exporte
(S3-T5); S4: 2 (S4-T1, S4-T4); S5: 2 (S5-T1, S5-T4); Plan-Statusdatei (S1-T5, S2-T4, S3-T6,
S4-T4, S5-T4).

**Ownership-Disziplin:** Jede Template-Datei gehört in S3 genau einer Welle und innerhalb der
Welle genau einem Task; `tests/test_no_role_routes_in_templates.py` gehört S3-T1 und S3-T3
(sequenziell, nie parallel); `docs/INDEX.md` gehört S4-T4 und S5-T4 (sequenziell); die
Provenienz- und MCP-Dokumente werden nur vom jeweils eigenen Slice fortgeschrieben.
`Parallel:` nur bei disjunkter Datei-Ownership: PG-S1-A {S1-T3, S1-T4}, PG-S2-A {S2-T2, S2-T3}.
S1/S2/S4/S5 sind untereinander parallelisierbar; S3 startet nach S1+S2 (Überlappung von 5
Templates) und ist intern strikt sequenziell.

**Verbleibende Risiken:** R-5 (Q3-Messzahl beim Slice-Start) wird erst in S3-T1/T6 geschlossen;
R-11 (Slice-Größe S3) bleibt strukturell und wird über drei Commits im selben PR beherrscht;
O-1 (Dreiteilung der Welle 2) ist freigabepflichtig, ändert aber keinen Datei-Scope.
